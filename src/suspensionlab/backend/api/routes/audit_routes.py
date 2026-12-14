"""
backend/api/routes/audit_routes.py
===================================
Tamper-Evident Engineering Governance & Audit Endpoints.

Enterprise teams track, verify, filter, and export cryptographic proof of who ran what, when, from where.
Backed by the durable `audit_logs` and `audit_outbox` tables.
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select, desc, asc, or_, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.audit import AuditLog, AuditOutbox
from suspensionlab.backend.security.audit import (
    verify_audit_db_chain_detailed,
    process_audit_outbox,
    build_canonical_audit_envelope,
    serialize_canonical_event,
)
from suspensionlab.backend.security.auth import require_permission, UserContext
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/audit", tags=["audit"])


# ─── Schemas ─────────────────────────────────────────────────────────────────

class AuditLogEntry(BaseModel):
    id: str
    sequence_number: int
    event: str
    user_id: str
    team_id: str | None = None
    artifact_id: str | None = None
    ip: str
    timestamp: str
    previous_hash: str
    hash: str
    metadata: dict
    canonical_event: Optional[str] = None


class VerificationResult(BaseModel):
    chain_integrity: str
    is_valid: bool
    total_records: int
    head_hash: Optional[str] = None
    error_details: Optional[dict] = None
    verified_at: str
    # What the verification actually covered: record count, sequence span, how many
    # sequence numbers between this account's rows belong to other accounts, and the
    # state of the whole sequence space the rows were written into.
    scope: Optional[dict] = None
    # One sentence saying what a valid chain does and does not prove. A hash chain is a
    # statement about the rows it contains; it is silent about an issuance that never got a
    # row, which is a loss this system can produce (a refused audit write, then a dead-lettered
    # outbox row). Carried on the response so the page cannot show "valid" without it.
    attestation: Optional[str] = None


class OutboxStatusResponse(BaseModel):
    pending: int
    processed: int
    failed: int
    dead_letter: int
    # A refusal is its own state, written by record_audit_event's fail-safe for an event whose
    # caller refused the artifact. Counting only FAILED/DEAD_LETTER hid every refusal: the
    # endpoint reported a clean outbox while a customer-visible refusal waited to be dead-lettered.
    refused: int
    healthy: bool


# Plans that include the audit ledger. SL-04: TEAM was missing, so a $499/yr
# Team Pass account was refused by construction even though the pricing page
# sells "Audit logs & REST API access" for that tier.
_AUDIT_PLANS = {"ENTERPRISE", "TEAM", "PRO"}

# How many rows one export may contain. The cap is a product decision, not a technical one, and
# it is recorded as such in docs/ENTERPRISE_ROADMAP.md (B-6). Until it is decided, the export
# says how many rows it left out rather than presenting the capped set as the whole ledger.
_EXPORT_ROW_CAP = 2000


def _require_enterprise(user: UserContext, action: str) -> None:
    if not user.can(Permission.AUDIT_READ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Permission Denied: User lacks AUDIT_READ capability. "
                "Organization admins and team owners/admins hold it; ask your admin for access."
            ),
        )
    from suspensionlab.backend.security.auth import _normalize_plan_key
    plan = _normalize_plan_key(getattr(user, "plan", ""))
    user_id = str(getattr(user, "user_id", ""))
    if plan not in _AUDIT_PLANS and user_id != "admin-001":
        raise HTTPException(
            status_code=403,
            detail=f"{action} requires the Enterprise or Team plan (current plan: {plan or 'FREE'}).",
        )


async def _scoped_query(
    user: dict,
    db: AsyncSession,
    search: Optional[str] = None,
    event_type: Optional[str] = None,
    actor_id: Optional[str] = None,
    artifact_id: Optional[str] = None,
    organization_id: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
):
    """Builds filtered query scoped to the user's team or individual permissions."""
    conditions = []

    # Cross-tenant organization access defense
    user_org = getattr(user, "organization_id", None)
    if organization_id is not None:
        if not user_org or str(organization_id) != str(user_org):
            raise HTTPException(status_code=403, detail="Cross-tenant access forbidden: Cannot access audit records of a different organization.")

    # Scope to user or team
    team_id = getattr(user, "team_id", None)
    if team_id:
        try:
            team_uuid = uuid.UUID(str(team_id))
            user_uuid = uuid.UUID(str(user.user_id))
            conditions.append(or_(AuditLog.team_id == team_uuid, AuditLog.user_id == user_uuid))
        except (ValueError, TypeError):
            conditions.append(AuditLog.user_id == uuid.UUID(str(user.user_id)))
    else:
        conditions.append(AuditLog.user_id == uuid.UUID(str(user.user_id)))

    if event_type:
        conditions.append(AuditLog.event.ilike(f"%{event_type}%"))

    if actor_id:
        try:
            conditions.append(AuditLog.user_id == uuid.UUID(str(actor_id)))
        except (ValueError, TypeError):
            pass

    if artifact_id:
        conditions.append(AuditLog.artifact_id.ilike(f"%{artifact_id}%"))

    if start_time:
        conditions.append(AuditLog.timestamp >= start_time)
    if end_time:
        conditions.append(AuditLog.timestamp <= end_time)

    if search:
        search_pattern = f"%{search}%"
        conditions.append(
            or_(
                AuditLog.event.ilike(search_pattern),
                AuditLog.artifact_id.ilike(search_pattern),
                AuditLog.ip.ilike(search_pattern),
                AuditLog.hash.ilike(search_pattern),
            )
        )

    return select(AuditLog).where(and_(*conditions))


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/logs", response_model=list[AuditLogEntry])
async def get_audit_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    search: Optional[str] = None,
    event_type: Optional[str] = None,
    user_id: Optional[str] = None,
    artifact_id: Optional[str] = None,
    organization_id: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Get durable, tamper-evident audit logs with filtering, search, and pagination."""
    _require_enterprise(user, "Audit logs")
    query = await _scoped_query(
        user, db,
        search=search,
        event_type=event_type,
        actor_id=user_id,
        artifact_id=artifact_id,
        organization_id=organization_id,
        start_time=start_time,
        end_time=end_time,
    )
    query = query.order_by(desc(AuditLog.sequence_number), desc(AuditLog.timestamp)).offset(skip).limit(limit)
    result = await db.execute(query)
    logs = result.scalars().all()

    entries = []
    for log in logs:
        envelope = build_canonical_audit_envelope(
            event_type=log.event,
            user_id=str(log.user_id) if log.user_id else None,
            team_id=str(log.team_id) if log.team_id else None,
            organization_id=str(log.organization_id) if log.organization_id else None,
            ip=log.ip,
            artifact_id=log.artifact_id,
            sequence_number=log.sequence_number,
            timestamp=log.timestamp,
            event_data=log.event_data or {},
        )
        entries.append(
            AuditLogEntry(
                id=str(log.id),
                sequence_number=log.sequence_number or 1,
                event=log.event,
                user_id=str(log.user_id) if log.user_id else "anonymous",
                team_id=str(log.team_id) if log.team_id else None,
                artifact_id=log.artifact_id,
                ip=log.ip or "unknown",
                timestamp=log.timestamp.isoformat() if log.timestamp else "",
                previous_hash=log.previous_hash or "GENESIS",
                hash=log.hash or "",
                metadata=log.event_data or {},
                canonical_event=serialize_canonical_event(envelope),
            )
        )
    return entries


@router.get("/verify", response_model=VerificationResult)
async def verify_chain(
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Live cryptographic verification of the rows this caller may read, against the chain they sit in."""
    _require_enterprise(user, "Audit verification")
    # Same row scope as /audit/logs, so the record count matches the rows on screen.
    team_id_str = str(user.team_id) if getattr(user, "team_id", None) else None
    user_id_str = str(user.user_id) if getattr(user, "user_id", None) else None

    is_valid, details = await verify_audit_db_chain_detailed(db, team_id=team_id_str, user_id=user_id_str)
    now_str = datetime.now(timezone.utc).isoformat()
    total_records = details.get("total_records", 0)
    attestation = (
        f"Integrity verified over {total_records} records. This does not attest that every "
        "issued artifact has a record: a report or share can be issued while its audit write "
        "fails, and a chain is silent about what it does not contain."
        if is_valid
        else (
            f"Integrity could not be verified over the {total_records} records checked. That "
            "check would not attest that every issued artifact has a record either."
        )
    )

    return VerificationResult(
        chain_integrity="VERIFIED_VALID" if is_valid else "TAMPER_DETECTED",
        is_valid=is_valid,
        total_records=total_records,
        head_hash=details.get("head_hash"),
        error_details=details if not is_valid else None,
        verified_at=now_str,
        scope=details.get("scope"),
        attestation=attestation,
    )


@router.get("/outbox/status", response_model=OutboxStatusResponse)
async def get_outbox_status(
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Inspect transactional outbox health metrics.

    Counts pending, processed, failed, dead-letter and refused rows. ``healthy`` is false when
    anything needs a human: a failed replay, a dead-letter, or a refusal waiting for the next
    flush. Pending rows do not count against it - an entry waiting for its first replay is the
    outbox working, not a fault - but nothing flushes automatically (only POST /outbox/flush
    calls the worker function), so a large pending count is worth reading as well.
    """
    _require_enterprise(user, "Outbox status")

    async def _count_status(s: str) -> int:
        q = select(func.count(AuditOutbox.id)).where(AuditOutbox.status == s)
        res = await db.execute(q)
        return int(res.scalar() or 0)

    pending = await _count_status("PENDING")
    processed = await _count_status("PROCESSED")
    failed = await _count_status("FAILED")
    dead_letter = await _count_status("DEAD_LETTER")
    refused = await _count_status("REFUSED")

    return OutboxStatusResponse(
        pending=pending,
        processed=processed,
        failed=failed,
        dead_letter=dead_letter,
        refused=refused,
        healthy=(dead_letter == 0 and failed == 0 and refused == 0),
    )


@router.post("/outbox/flush")
async def flush_outbox(
    max_batch: int = Query(50, ge=1, le=200),
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Process pending transactional outbox events sequentially into the hash chain."""
    _require_enterprise(user, "Outbox flush")
    result = await process_audit_outbox(db, max_batch=max_batch)
    return {"status": "ok", "processed_metrics": result}


@router.get("/export")
async def export_audit_logs(
    format: str = Query("csv", pattern="^(csv|json)$"),
    search: Optional[str] = None,
    event_type: Optional[str] = None,
    organization_id: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Export cryptographically verifiable tamper-evident audit records in CSV or JSON format.

    The export is capped at _EXPORT_ROW_CAP rows, ordered by sequence ascending, so the rows it
    leaves out are the most recent ones. Both formats therefore state the counts: how many rows
    the filters match before the cap, how many are in the file, and whether the cap bit. An
    export that silently drops the newest records while reporting itself as the total is worse
    than no export, because it is the artifact someone hands to a customer.
    """
    _require_enterprise(user, "Audit log export")
    base_query = await _scoped_query(
        user, db,
        search=search,
        event_type=event_type,
        organization_id=organization_id,
        start_time=start_time,
        end_time=end_time,
    )
    # Counted before the cap, so the file can say what it left out. Same filters, same scope.
    count_res = await db.execute(select(func.count()).select_from(base_query.subquery()))
    rows_in_ledger = int(count_res.scalar() or 0)
    query = base_query.order_by(asc(AuditLog.sequence_number), asc(AuditLog.timestamp)).limit(_EXPORT_ROW_CAP)
    res = await db.execute(query)
    logs = res.scalars().all()
    truncated = len(logs) < rows_in_ledger

    # Verify cryptographic integrity of the rows this export contains
    team_id_str = str(user.team_id) if getattr(user, "team_id", None) else None
    user_id_str = str(user.user_id) if getattr(user, "user_id", None) else None
    is_valid, details = await verify_audit_db_chain_detailed(db, team_id=team_id_str, user_id=user_id_str)
    integrity_status = "VERIFIED_VALID" if is_valid else "TAMPER_DETECTED"

    if format == "json":
        export_records = []
        for l in logs:
            env = build_canonical_audit_envelope(
                event_type=l.event,
                user_id=str(l.user_id) if l.user_id else None,
                team_id=str(l.team_id) if l.team_id else None,
                organization_id=str(l.organization_id) if l.organization_id else None,
                ip=l.ip,
                artifact_id=l.artifact_id,
                sequence_number=l.sequence_number,
                timestamp=l.timestamp,
                event_data=l.event_data or {},
            )
            export_records.append({
                "id": str(l.id),
                "sequence_number": l.sequence_number or 1,
                "event": l.event,
                "user_id": str(l.user_id) if l.user_id else None,
                "team_id": str(l.team_id) if l.team_id else None,
                "artifact_id": l.artifact_id,
                "ip": l.ip,
                "timestamp": l.timestamp.isoformat() if l.timestamp else "",
                "previous_hash": l.previous_hash or "GENESIS",
                "hash": l.hash or "",
                "metadata": l.event_data or {},
                "canonical_payload": serialize_canonical_event(env),
            })

        data = {
            "chain_integrity": integrity_status,
            # What the stamp covers, said plainly: the caller's whole scope, not the filtered
            # rows in this file. A filtered export must not read as per-row provenance.
            "chain_verified_scope": (
                f"Chain verified over the caller's whole scope "
                f"({details.get('total_records', 0)} records), not over the {len(logs)} rows "
                f"this export contains."
            ),
            "rows_in_ledger": rows_in_ledger,
            "records_exported": len(logs),
            "truncated": truncated,
            "head_hash": details.get("head_hash"),
            "verification_algorithm": "SHA-256 Tamper-Evident Hash Chain",
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "records": export_records,
        }
        return JSONResponse(content=data)

    elif format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Sequence #", "ID", "Event", "User ID", "Team ID", "Artifact ID", "IP", "Timestamp",
            "Previous Hash (SHA-256)", "Record Hash (SHA-256)", "Chain Integrity (scope)"
        ])
        # The stamp describes the chain verification, which covers the caller's whole scope. It
        # is repeated per row because CSV has one place to put it, so it names its own scope
        # rather than reading as a per-row verdict on a filtered export.
        scope_stamp = (
            f"{integrity_status} over {details.get('total_records', 0)} in-scope records"
        )
        for l in logs:
            writer.writerow([
                l.sequence_number or 1,
                str(l.id),
                l.event,
                str(l.user_id) if l.user_id else "",
                str(l.team_id) if l.team_id else "",
                l.artifact_id or "",
                l.ip or "",
                l.timestamp.isoformat() if l.timestamp else "",
                l.previous_hash or "GENESIS",
                l.hash or "",
                scope_stamp,
            ])
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=audit_export.csv",
                "X-Audit-Chain-Integrity": integrity_status,
                "X-Audit-Head-Hash": details.get("head_hash") or "",
                "X-Audit-Rows-Exported": str(len(logs)),
                "X-Audit-Rows-In-Ledger": str(rows_in_ledger),
                "X-Audit-Truncated": "true" if truncated else "false",
            },
        )


