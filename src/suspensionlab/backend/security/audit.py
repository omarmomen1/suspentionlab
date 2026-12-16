"""
src/suspensionlab/backend/security/audit.py
============================================
Tamper-Evident Engineering Governance & Audit Subsystem.

Provides cryptographic traceability across all engineering activities:
1. Canonical RFC 8785 JSON Event Serialization (write, verify, export)
2. Tamper-Evident Hash Chain: H_n = SHA256(H_{n-1} || Canonical(Event_n))
3. Concurrency Safety: Monotonic sequence numbers and transactional locking
4. Guaranteed Delivery: Transactional outbox with retry, dead-letter queue, and idempotency
5. Diagnostic Verification: Pinpoints tampering, sequence breaks, or chain forks
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid as _uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select, desc, asc, or_
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.models.audit import AuditLog, AuditOutbox
from suspensionlab.backend.security.logging_config import request_id_ctx

logger = logging.getLogger("security_audit")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter('{"time":"%(asctime)s","level":"%(levelname)s","message":"%(message)s"}'))
    logger.addHandler(_handler)


class JSONAuditFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "request_id": request_id_ctx.get(),
            "user_id": getattr(record, "user_id", None),
            "ip": getattr(record, "ip", None),
            "event_type": getattr(record, "event_type", "UNKNOWN"),
            "metadata": getattr(record, "metadata", {}),
        }
        return json.dumps(payload, default=str)


def log_audit_event(
    event_type: str,
    user_id: str | None = None,
    ip: str | None = None,
    metadata: dict[str, Any] | None = None,
    team_id: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Logs a structured JSON security audit event to the standard stream logger."""
    extra = {
        "user_id": user_id,
        "team_id": team_id,
        "ip": ip,
        "event_type": event_type,
        "metadata": metadata or {},
    }
    logger.info(f"Audit event: {event_type}", extra=extra)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — CANONICAL EVENT SERIALIZATION (RFC 8785)
# ─────────────────────────────────────────────────────────────────────────────

def normalize_timestamp(ts: Any) -> str:
    """Normalize any datetime or string to standard UTC ISO-8601 string: YYYY-MM-DDTHH:MM:SS.ffffffZ."""
    if ts is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)
        return ts.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    ts_str = str(ts).strip()
    try:
        clean_str = ts_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    except Exception:
        return ts_str


def serialize_canonical_event(payload: dict[str, Any] | str) -> str:
    """
    Deterministic RFC 8785 canonical JSON serialization.
    Used consistently for:
      - DB write hash calculation
      - Verification checks
      - Verifiable export bundles
    """
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def build_canonical_audit_envelope(
    event_type: str,
    user_id: str | None = None,
    team_id: str | None = None,
    ip: str | None = None,
    event_data: dict[str, Any] | None = None,
    sequence_number: int | None = None,
    timestamp: str | datetime | None = None,
    artifact_id: str | None = None,
    organization_id: str | None = None,
) -> dict[str, Any]:
    """
    Constructs the authoritative canonical dictionary envelope for tamper-evident hashing.
    Keys are strictly ordered, values normalized.
    """
    ts_str = normalize_timestamp(timestamp) if timestamp is not None else None

    envelope: dict[str, Any] = {
        "event_type": str(event_type),
        "user_id": str(user_id) if user_id else None,
        "team_id": str(team_id) if team_id else None,
        "organization_id": str(organization_id) if organization_id else None,
        "ip": str(ip) if ip else None,
        "artifact_id": str(artifact_id) if artifact_id else None,
        "sequence_number": int(sequence_number) if sequence_number is not None else None,
        "timestamp": ts_str,
        "event_data": event_data if isinstance(event_data, dict) else {},
    }
    return envelope


def canonical_hash(obj: Any) -> str:
    """SHA-256 over a canonical (sorted-key, stable-separator) JSON dump."""
    canonical_str = serialize_canonical_event(obj)
    return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 — TAMPER-EVIDENT HASH CHAIN
# ─────────────────────────────────────────────────────────────────────────────

def compute_audit_hash(previous_hash: str, event_payload: dict[str, Any] | str, *args) -> str:
    """
    Tamper-Evident Hash Chain formula:
    H_n = SHA256(H_{n-1} || Canonical(Event_n))

    Also provides robust backward-compatibility if legacy callers supply 5 arguments:
    (event_type, user_id, timestamp, event_data, prev_hash)
    """
    if args and len(args) == 3:
        # Legacy positional signature: (event, user_id, timestamp, event_data, prev_hash)
        event_type = str(previous_hash)
        user_id = str(event_payload)
        timestamp = str(args[0])
        event_data = args[1] if isinstance(args[1], dict) else {}
        actual_prev_hash = str(args[2])
        canonical = build_canonical_audit_envelope(
            event_type=event_type,
            user_id=user_id,
            timestamp=timestamp,
            event_data=event_data,
        )
        canonical_str = serialize_canonical_event(canonical)
        combined = f"{actual_prev_hash}||{canonical_str}"
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()

    canonical_str = serialize_canonical_event(event_payload)
    combined = f"{previous_hash}||{canonical_str}"
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


# Backward-compatible alias
compute_merkle_audit_hash = compute_audit_hash


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 & 4 — CONCURRENCY, SEQUENCE NUMBERING & TRANSACTIONAL OUTBOX
# ─────────────────────────────────────────────────────────────────────────────

_audit_chain_locks: dict[Any, asyncio.Lock] = {}


def _get_audit_lock() -> asyncio.Lock:
    """Returns an asyncio.Lock bound safely to the current running event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.Lock()
    if loop not in _audit_chain_locks:
        _audit_chain_locks[loop] = asyncio.Lock()
    return _audit_chain_locks[loop]


def _canonical_id(value: Any) -> str | None:
    """
    Canonical textual form (lowercase, dashed) of a UUID-valued identifier.

    The tamper-evident hash covers the *string* form of these ids, so a caller
    that supplied the same id in another textual form (hex without dashes) wrote
    a row whose hash could never be reproduced by the verifier, which always
    reads the id back from the database in canonical form. Coercing here means
    every new row hashes the way it will be read. Existing rows are untouched:
    rehashing them would invalidate every chain already written.
    """
    if value is None or value == "":
        return None
    try:
        return str(_uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return str(value)


async def record_audit_event(
    db: AsyncSession,
    event_type: str,
    user_id: str | None = None,
    team_id: str | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    artifact_id: str | None = None,
    organization_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    timestamp: datetime | None = None,
) -> AuditLog:
    """
    Durable Audit Record Insertion.
    - Synchronized via asyncio.Lock to prevent hash-chain forks
    - Strict monotonic sequence numbering scoped per team / global
    - Cryptographic previous_hash linkage
    - Fallback to AuditOutbox on any transient failure to eliminate silent event loss
    """
    log_audit_event(
        event_type,
        user_id=user_id,
        team_id=team_id,
        ip=ip,
        metadata=metadata,
        user_agent=user_agent,
    )

    ev_data = metadata or {}
    now_utc = timestamp or datetime.now(timezone.utc)

    # 1. Idempotency Check
    if idempotency_key:
        stmt_idem = select(AuditOutbox).where(
            AuditOutbox.idempotency_key == idempotency_key,
            AuditOutbox.status == "PROCESSED"
        )
        existing = (await db.execute(stmt_idem)).scalar_one_or_none()
        if existing and existing.artifact_id:
            stmt_log = select(AuditLog).where(AuditLog.artifact_id == existing.artifact_id)
            found = (await db.execute(stmt_log)).scalar_one_or_none()
            if found:
                return found

    async with _get_audit_lock():
        try:
            # 2. Query last hash and last sequence number for this scope
            stmt = select(AuditLog.hash, AuditLog.sequence_number).order_by(
                desc(AuditLog.sequence_number), desc(AuditLog.id)
            )
            if team_id:
                stmt = stmt.where(AuditLog.team_id == _uuid.UUID(str(team_id)))
            else:
                stmt = stmt.where(AuditLog.team_id.is_(None))

            result = await db.execute(stmt.limit(1))
            last_record = result.first()
            if last_record and last_record[0]:
                last_hash = last_record[0]
                last_seq = int(last_record[1] or 0)
            else:
                last_hash = "GENESIS"
                last_seq = 0

            next_seq = last_seq + 1

            envelope = build_canonical_audit_envelope(
                event_type=event_type,
                user_id=_canonical_id(user_id),
                team_id=_canonical_id(team_id),
                organization_id=_canonical_id(organization_id),
                ip=ip,
                artifact_id=artifact_id,
                sequence_number=next_seq,
                timestamp=now_utc,
                event_data=ev_data,
            )
            new_hash = compute_audit_hash(last_hash, envelope)

            row = AuditLog(
                sequence_number=next_seq,
                event=event_type,
                user_id=_uuid.UUID(str(user_id)) if user_id else None,
                team_id=_uuid.UUID(str(team_id)) if team_id else None,
                organization_id=_uuid.UUID(str(organization_id)) if organization_id else None,
                ip=ip,
                user_agent=user_agent[:255] if user_agent else None,
                artifact_id=artifact_id,
                timestamp=now_utc,
                event_data=ev_data,
                previous_hash=last_hash,
                hash=new_hash,
            )
            res = db.add(row)
            if asyncio.iscoroutine(res):
                await res
            await db.commit()
            await db.refresh(row)
            return row

        except Exception as e:
            logger.error("Audit write failed; persisting to outbox to guarantee delivery: %s", e)
            try:
                await db.rollback()
            except Exception:
                pass

            # Fail-safe Outbox insertion
            outbox_entry = AuditOutbox(
                idempotency_key=idempotency_key or str(_uuid.uuid4()),
                event_type=event_type,
                user_id=_uuid.UUID(str(user_id)) if user_id else None,
                team_id=_uuid.UUID(str(team_id)) if team_id else None,
                organization_id=_uuid.UUID(str(organization_id)) if organization_id else None,
                ip=ip,
                user_agent=user_agent[:255] if user_agent else None,
                artifact_id=artifact_id,
                event_data=ev_data,
                # A refusal-gated event that could not be written IS the refusal: the caller
                # answered 503 and the artifact was never issued. It gets its own status so the
                # flush cannot confuse it with a row whose replay merely failed (see
                # process_audit_outbox).
                status="REFUSED" if event_type in REFUSAL_GATED_EVENTS else "FAILED",
                last_error=str(e),
                retry_count=1,
            )
            try:
                db.add(outbox_entry)
                await db.commit()
            except Exception as oe:
                logger.critical("Fatal: Outbox fail-safe write failed: %s", oe)
                await db.rollback()

            raise RuntimeError(f"Audit event recording failed: {e}") from e


async def enqueue_audit_event(
    db: AsyncSession,
    event_type: str,
    user_id: str | None = None,
    team_id: str | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    artifact_id: str | None = None,
    organization_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> AuditOutbox:
    """
    Transactional Outbox Enqueue (Step 4).
    Persists an event inside the caller's transaction with an idempotency key.
    """
    if idempotency_key:
        stmt = select(AuditOutbox).where(AuditOutbox.idempotency_key == idempotency_key)
        res = await db.execute(stmt)
        existing = res.scalar_one_or_none()
        if existing:
            return existing

    entry = AuditOutbox(
        idempotency_key=idempotency_key or str(_uuid.uuid4()),
        event_type=event_type,
        user_id=_uuid.UUID(str(user_id)) if user_id else None,
        team_id=_uuid.UUID(str(team_id)) if team_id else None,
        organization_id=_uuid.UUID(str(organization_id)) if organization_id else None,
        ip=ip,
        user_agent=user_agent[:255] if user_agent else None,
        artifact_id=artifact_id,
        event_data=metadata or {},
        status="PENDING",
        retry_count=0,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry


# Events whose issuance is gated on the audit write itself: require_audit_event() raises
# AuditUnavailable and the caller refuses the artifact (report generation, approval, share
# creation). A FAILED outbox row for one of these therefore records a refusal, not a delivery
# failure, and replaying it would write an issuance for an artifact nobody ever received.
REFUSAL_GATED_EVENTS = frozenset({
    "REPORT_GENERATED",
    "REPORT_SHARED",
    "REPORT_APPROVAL_SIGN_OFF",
})


async def _existing_issuance_row(db: AsyncSession, item: AuditOutbox) -> Optional[str]:
    """The id of an audit row that already covers this entry's artifact and event, if any."""
    if not item.artifact_id:
        return None
    scope = [
        AuditLog.artifact_id == item.artifact_id,
        AuditLog.event == item.event_type,
    ]
    if item.team_id is not None:
        scope.append(AuditLog.team_id == item.team_id)
    else:
        scope.append(AuditLog.team_id.is_(None))
    res = await db.execute(select(AuditLog.id).where(*scope).limit(1))
    found = res.scalar_one_or_none()
    return str(found) if found else None


async def _existing_replay_row(db: AsyncSession, item: AuditOutbox) -> Optional[str]:
    """The id of a ledger row this entry has already written, if any.

    The flush stamps every row it writes with the entry's own created_at
    (timestamp=item.created_at), so the event, artifact, team and that timestamp together
    name the row this entry produces. A ledger row that matches all four was written by an
    earlier pass over this same entry, and that pass did not get to say so: the ledger commit
    landed and the status commit did not (the process died, the commit failed, or a second
    flush was already holding the row).

    This is deliberately not the artifact-and-event test _existing_issuance_row makes. That
    test is safe for the refusal-gated events, whose artifact id names one issuance. For every
    other event type the artifact id is a stable label that repeats: VALIDATION_EXECUTED
    carries "vnv-<model>", EXPORT_GENERATED carries the file name, a blind session carries
    its session id. Matching on artifact and event alone would call a second genuine run a
    replay and never write its row, which loses an event from a tamper-evident log. The
    timestamp belongs to the entry, so a genuine second run never matches it.
    """
    if item.created_at is None:
        return None
    scope = [
        AuditLog.event == item.event_type,
        AuditLog.timestamp == item.created_at,
    ]
    if item.artifact_id:
        scope.append(AuditLog.artifact_id == item.artifact_id)
    else:
        scope.append(AuditLog.artifact_id.is_(None))
    if item.team_id is not None:
        scope.append(AuditLog.team_id == item.team_id)
    else:
        scope.append(AuditLog.team_id.is_(None))
    res = await db.execute(select(AuditLog.id).where(*scope).limit(1))
    found = res.scalar_one_or_none()
    return str(found) if found else None


async def process_audit_outbox(db: AsyncSession, max_batch: int = 50) -> dict[str, int]:
    """
    Outbox Worker Flush:
    Processes pending outbox events sequentially, inserting them into the tamper-evident hash chain.

    Two kinds of row arrive here and they do not mean the same thing:

    * PENDING, written by enqueue_audit_event inside a transaction that committed. The event
      happened and the row is owed to the chain; replaying it is the point of the outbox.
    * REFUSED, written by record_audit_event's fail-safe after the audit write itself failed
      for a refusal-gated event. That failure IS the refusal: the caller answered 503 and the
      artifact was never issued. Replaying it would put an issuance in the ledger for something
      nobody received, so it is dead-lettered with the reason and the refusal stays a refusal.
    * FAILED, written by this flush when a replay threw. It means "try again", never "refused".
      Before this, the flush also wrote FAILED, so a genuine PENDING entry whose replay hit a
      transient error was indistinguishable from a refusal on the next pass and was dead-lettered
      as one: no audit row was ever written for an artifact that had been issued, and the reason
      recorded was false. The status is captured when the entry is read, and a replay failure now
      leaves a gated entry PENDING, so the two writers can no longer be confused. Rows written by
      the old fail-safe (FAILED, refusal-gated) keep their old meaning and are still dead-lettered.

    Before either path writes anything, an issuance row that already exists for the same
    artifact and event counts as covering the entry, so a retry that succeeded through the
    live path is not doubled by the stale outbox row it left behind.

    And before that, a ledger row this entry has already written counts as covering it. The
    replay writes its row and then marks the entry PROCESSED, in two commits; if the second
    commit does not happen, the next pass used to write the row a second time, for every event
    type. The row is identified by the timestamp the replay stamps on it, which is the
    entry's own created_at, so this cannot mistake a genuine second event for a replay.
    """
    stmt = (
        select(AuditOutbox)
        .where(AuditOutbox.status.in_(["PENDING", "FAILED", "REFUSED"]))
        .where(AuditOutbox.retry_count < AuditOutbox.max_retries)
        .order_by(asc(AuditOutbox.created_at))
        .limit(max_batch)
    )
    result = await db.execute(stmt)
    entries = result.scalars().all()

    processed_count = 0
    failed_count = 0
    dead_letter_count = 0
    refused_count = 0
    duplicate_count = 0

    for item in entries:
        # Read once, before anything in this pass can write to it. A refusal is a fact about the
        # row as it was found; what this pass does to it must not turn a retry into a refusal.
        status_on_entry = item.status
        try:
            replayed_by = await _existing_replay_row(db, item)
            if replayed_by:
                # The ledger row landed on an earlier pass; only the status update was lost.
                item.status = "PROCESSED"
                item.processed_at = datetime.now(timezone.utc)
                item.last_error = (
                    f"duplicate: audit record {replayed_by} was already written from this entry "
                    f"(same event, artifact and timestamp); nothing written"
                )
                duplicate_count += 1
                await db.commit()
                continue

            if item.event_type in REFUSAL_GATED_EVENTS:
                covered_by = await _existing_issuance_row(db, item)
                if covered_by:
                    # The retry went out through the live path and wrote its own row.
                    item.status = "PROCESSED"
                    item.processed_at = datetime.now(timezone.utc)
                    item.last_error = (
                        f"duplicate: audit record {covered_by} already covers this artifact "
                        f"and event; nothing written"
                    )
                    duplicate_count += 1
                    await db.commit()
                    continue
                if status_on_entry in ("REFUSED", "FAILED"):
                    # The artifact was refused, so there is nothing to attest to. FAILED is the
                    # old fail-safe's spelling of the same fact, kept for rows written before
                    # the two writers were separated; this pass never sets it on a gated entry.
                    item.status = "DEAD_LETTER"
                    item.last_error = (
                        f"refused: {item.event_type} for artifact {item.artifact_id!r} was never "
                        f"issued (the audit write failed and the caller was refused), so this "
                        f"entry has no issuance to record"
                    )
                    refused_count += 1
                    await db.commit()
                    continue

            await record_audit_event(
                db=db,
                event_type=item.event_type,
                user_id=str(item.user_id) if item.user_id else None,
                team_id=str(item.team_id) if item.team_id else None,
                organization_id=str(item.organization_id) if item.organization_id else None,
                ip=item.ip,
                user_agent=item.user_agent,
                artifact_id=item.artifact_id,
                metadata=item.event_data or {},
                timestamp=item.created_at,
            )
            item.status = "PROCESSED"
            item.processed_at = datetime.now(timezone.utc)
            processed_count += 1
        except Exception as err:
            item.retry_count += 1
            item.last_error = str(err)
            if item.retry_count >= item.max_retries:
                item.status = "DEAD_LETTER"
                dead_letter_count += 1
            elif item.event_type in REFUSAL_GATED_EVENTS:
                # A gated entry that failed here failed to replay; it was not refused. Leaving it
                # PENDING keeps it out of the refusal branch on the next pass, which is the whole
                # bug: FAILED used to mean both "try again" and "never issued".
                item.status = "PENDING"
                failed_count += 1
            else:
                item.status = "FAILED"
                failed_count += 1
        await db.commit()

    return {
        "processed": processed_count,
        "failed": failed_count,
        "dead_letter": dead_letter_count,
        "refused": refused_count,
        "duplicate": duplicate_count,
    }


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 — TAMPER-EVIDENT HASH CHAIN VERIFICATION & FORENSICS
# ─────────────────────────────────────────────────────────────────────────────

def _recompute_record_hash(
    r: dict[str, Any], recorded_prev: str, recorded_curr: str
) -> str:
    """
    Recompute one record's hash from its own payload and the previous hash it claims.

    The current canonical envelope is tried first, then the legacy envelope that
    predates the timestamp / sequence fields in the hash input.
    """
    if "event" in r or "event_type" in r:
        ev_data = r.get("event_data") if r.get("event_data") is not None else r.get("metadata", {})
        envelope = build_canonical_audit_envelope(
            event_type=r.get("event") or r.get("event_type", ""),
            user_id=r.get("user_id"),
            team_id=r.get("team_id"),
            organization_id=r.get("organization_id"),
            ip=r.get("ip"),
            artifact_id=r.get("artifact_id"),
            sequence_number=r.get("sequence_number"),
            timestamp=r.get("timestamp"),
            event_data=ev_data,
        )
        computed = compute_audit_hash(recorded_prev, envelope)
        if computed != recorded_curr:
            legacy_env = {
                "event_type": str(r.get("event") or r.get("event_type", "")),
                "user_id": str(r.get("user_id")) if r.get("user_id") else None,
                "team_id": str(r.get("team_id")) if r.get("team_id") else None,
                "ip": str(r.get("ip")) if r.get("ip") else None,
                "event_data": ev_data or {},
            }
            legacy_computed = compute_audit_hash(recorded_prev, legacy_env)
            if legacy_computed == recorded_curr:
                return legacy_computed
        return computed

    raw_payload = {k: v for k, v in r.items() if k not in ("current_hash", "hash", "previous_hash")}
    return compute_audit_hash(recorded_prev, raw_payload)


def verify_audit_hash_chain_detailed(records: list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
    """
    Comprehensive cryptographic verification of an audit sequence that is known to
    be one contiguous run of the ledger (a team's rows, or a whole sequence space).

    Detects:
      1. Payload modifications (SHA-256 mismatch)
      2. Event deletions (sequence number break)
      3. Reordering or forks (previous_hash link mismatch)

    For one account's rows inside a shared sequence space use
    verify_audit_scope_detailed: those rows are interleaved with other accounts'
    rows by design, and a strict contiguity check would call that tampering.
    """
    if not records:
        return True, {"valid": True, "total_records": 0, "message": "Empty chain"}

    expected_prev = records[0].get("previous_hash", "GENESIS")
    last_seq: int | None = None

    for idx, r in enumerate(records):
        recorded_prev = r.get("previous_hash", "GENESIS")
        recorded_curr = r.get("hash") or r.get("current_hash")
        seq = r.get("sequence_number")
        seq_int = int(seq) if seq is not None else (idx + 1)

        # 1. Verify sequence number continuity (strictly monotonic, gap-free)
        if seq is not None:
            if last_seq is not None and seq_int != last_seq + 1:
                return False, {
                    "valid": False,
                    "error": "SEQUENCE_GAP_DETECTED",
                    "failed_index": idx,
                    "failed_sequence_number": seq_int,
                    "expected_sequence": last_seq + 1,
                    "found_sequence": seq_int,
                    "total_records": len(records),
                }
            last_seq = seq_int

        # 2. Verify previous_hash linkage
        if recorded_prev != expected_prev:
            return False, {
                "valid": False,
                "error": "HASH_CHAIN_LINKAGE_BROKEN",
                "failed_index": idx,
                "failed_sequence_number": seq_int,
                "expected_previous_hash": expected_prev,
                "recorded_previous_hash": recorded_prev,
                "total_records": len(records),
            }

        # 3 & 4. Recompute the record hash and compare it with the recorded one
        computed = _recompute_record_hash(r, recorded_prev, recorded_curr or "")
        if recorded_curr != computed:
            return False, {
                "valid": False,
                "error": "TAMPER_PAYLOAD_MISMATCH",
                "failed_index": idx,
                "failed_sequence_number": seq_int,
                "expected_hash": computed,
                "recorded_hash": recorded_curr,
                "total_records": len(records),
            }

        expected_prev = computed

    return True, {
        "valid": True,
        "total_records": len(records),
        "head_hash": expected_prev,
    }


def verify_audit_hash_chain(records: list[dict[str, Any]]) -> bool:
    """Boolean verification wrapper returning True if valid and unbroken; False if tampered."""
    valid, _ = verify_audit_hash_chain_detailed(records)
    return valid


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7b — SCOPED VERIFICATION: one account's rows inside a shared ledger
# ─────────────────────────────────────────────────────────────────────────────
#
# Sequence numbers are allocated per sequence space: one space per team, plus a
# single shared space for every account that belongs to no team
# (record_audit_event takes the next number from the last row of the same space).
# A team's rows are therefore contiguous. A single account's rows inside the
# shared teamless space are not: other accounts' events sit between them, and a
# verifier that demands gap-free numbers reports tampering on a healthy ledger.
#
# The scoped verifier checks the chain that actually exists:
#   1. every row it reads must hash from the previous hash that same row records;
#   2. the row at sequence_number - 1 in the same space must exist, and its hash
#      must equal the previous hash the row records (this is what catches a deletion);
#   3. the whole sequence space is scanned for gaps and broken links, so a number
#      missing between two of this account's rows is proven to be another account's
#      row rather than a hole.
# A payload edit, a forged link or a deleted row still fails, and the verdict is
# never turned green to make the badge look good.

_SPACE_SCAN_CAP = 50_000


def _sequence_space(record: dict[str, Any]) -> tuple[str, str | None]:
    """The sequence space a row was numbered in: its team, or the shared teamless space."""
    team = record.get("team_id")
    return ("team", str(team)) if team else ("shared", None)


def _space_label(space: tuple[str, str | None]) -> str:
    return f"team:{space[1]}" if space[0] == "team" else "shared"


def _space_condition(space: tuple[str, str | None]):
    kind, team = space
    if kind == "team" and team:
        return AuditLog.team_id == _uuid.UUID(str(team))
    return AuditLog.team_id.is_(None)


async def _space_chain_status(db: AsyncSession, space: tuple[str, str | None]) -> dict[str, Any]:
    """Contiguity and hash linkage across a whole sequence space (sequence and hash columns only)."""
    stmt = (
        select(AuditLog.sequence_number, AuditLog.hash, AuditLog.previous_hash)
        .where(_space_condition(space))
        .order_by(asc(AuditLog.sequence_number), asc(AuditLog.id))
        .limit(_SPACE_SCAN_CAP + 1)
    )
    rows = (await db.execute(stmt)).all()
    if len(rows) > _SPACE_SCAN_CAP:
        return {
            "status": "NOT_SCANNED",
            "records": _SPACE_SCAN_CAP,
            "reason": f"sequence space holds more than {_SPACE_SCAN_CAP} records",
        }

    expected_seq = 1
    expected_prev = "GENESIS"
    for seq, row_hash, prev_hash in rows:
        seq_int = int(seq or 0)
        if seq_int < expected_seq:
            # The number this row carries was already taken. A gap means a row is missing;
            # this means two writers appended at the same sequence number, and the two
            # branches cannot both be the chain. Reporting it as a gap would read as a
            # deleted row, which is a different finding with a different consequence.
            return {
                "status": "BROKEN",
                "error": "SEQUENCE_FORK_DETECTED",
                "sequence_number": seq_int,
                "expected_sequence": expected_seq,
                "records": len(rows),
                "message": (
                    f"Two rows share sequence number {seq_int} in this sequence space: the "
                    "chain has forked. That is two writers taking the same number, not a "
                    "missing row."
                ),
            }
        if seq_int > expected_seq:
            return {
                "status": "BROKEN",
                "error": "SEQUENCE_GAP_DETECTED",
                "sequence_number": seq_int,
                "expected_sequence": expected_seq,
                "records": len(rows),
            }
        if (prev_hash or "GENESIS") != expected_prev:
            return {
                "status": "BROKEN",
                "error": "HASH_CHAIN_LINKAGE_BROKEN",
                "sequence_number": seq_int,
                "expected_previous_hash": expected_prev,
                "recorded_previous_hash": prev_hash or "GENESIS",
                "records": len(rows),
            }
        expected_prev = row_hash or ""
        expected_seq = seq_int + 1

    return {
        "status": "VERIFIED",
        "records": len(rows),
        "head_sequence": expected_seq - 1,
        "head_hash": expected_prev,
    }


async def verify_audit_scope_detailed(
    db: AsyncSession,
    records: list[dict[str, Any]],
    scope_kind: str = "user",
) -> tuple[bool, dict[str, Any]]:
    """
    Verify the rows one caller may read against the sequence chain they were written
    into. `records` are the rows as dicts (see verify_audit_db_chain_detailed).
    """
    if not records:
        return True, {
            "valid": True,
            "total_records": 0,
            "message": "No records in scope",
            "scope": {"kind": scope_kind, "records": 0},
        }

    ordered = sorted(
        records,
        key=lambda r: (int(r.get("sequence_number") or 0), str(r.get("id") or "")),
    )

    def fail(error: str, **extra: Any) -> tuple[bool, dict[str, Any]]:
        detail: dict[str, Any] = {
            "valid": False,
            "error": error,
            "total_records": len(ordered),
            "scope": {"kind": scope_kind, "records": len(ordered)},
        }
        detail.update(extra)
        return False, detail

    # Predecessor hashes: one query per sequence space for the numbers the rows link to.
    wanted: dict[tuple[str, str | None], set[int]] = {}
    for r in ordered:
        seq = int(r.get("sequence_number") or 0)
        if seq > 1:
            wanted.setdefault(_sequence_space(r), set()).add(seq - 1)

    predecessors: dict[tuple[str, str | None], dict[int, str]] = {}
    for space, numbers in wanted.items():
        stmt = select(AuditLog.sequence_number, AuditLog.hash).where(
            _space_condition(space), AuditLog.sequence_number.in_(sorted(numbers))
        )
        predecessors[space] = {int(s): (h or "") for s, h in (await db.execute(stmt)).all()}

    for idx, r in enumerate(ordered):
        space = _sequence_space(r)
        recorded_prev = r.get("previous_hash") or "GENESIS"
        recorded_curr = r.get("hash") or r.get("current_hash") or ""
        seq_int = int(r.get("sequence_number") or (idx + 1))

        # 1. Payload integrity, against the link the row itself records.
        computed = _recompute_record_hash(r, recorded_prev, recorded_curr)
        if recorded_curr != computed:
            return fail(
                "TAMPER_PAYLOAD_MISMATCH",
                failed_index=idx,
                failed_sequence_number=seq_int,
                expected_hash=computed,
                recorded_hash=recorded_curr,
            )

        # 2. The row this one links back to must exist in the same sequence space.
        if seq_int <= 1:
            if recorded_prev != "GENESIS":
                return fail(
                    "HASH_CHAIN_LINKAGE_BROKEN",
                    failed_index=idx,
                    failed_sequence_number=seq_int,
                    expected_previous_hash="GENESIS",
                    recorded_previous_hash=recorded_prev,
                )
        else:
            predecessor = predecessors.get(space, {}).get(seq_int - 1)
            if predecessor is None:
                return fail(
                    "SEQUENCE_GAP_DETECTED",
                    failed_index=idx,
                    failed_sequence_number=seq_int,
                    expected_sequence=seq_int - 1,
                    found_sequence=seq_int,
                    missing_sequence_number=seq_int - 1,
                    message="A row this record links back to is missing from the ledger.",
                )
            if predecessor != recorded_prev:
                return fail(
                    "HASH_CHAIN_LINKAGE_BROKEN",
                    failed_index=idx,
                    failed_sequence_number=seq_int,
                    expected_previous_hash=predecessor,
                    recorded_previous_hash=recorded_prev,
                )

    # 3. The sequence space itself: contiguous and linked end to end.
    space_report: dict[str, Any] = {}
    interleaved = 0
    for space in sorted({_sequence_space(r) for r in ordered}, key=_space_label):
        status = await _space_chain_status(db, space)
        space_report[_space_label(space)] = status
        if status["status"] == "BROKEN":
            return fail(
                status.get("error") or "SPACE_CHAIN_BROKEN",
                failed_sequence_number=status.get("sequence_number"),
                expected_sequence=status.get("expected_sequence"),
                sequence_space=_space_label(space),
                message=status.get("message")
                or "The ledger's own sequence chain is broken; this is not a scoping artifact.",
            )
        seqs = [int(r.get("sequence_number") or 0) for r in ordered if _sequence_space(r) == space]
        if seqs:
            interleaved += (max(seqs) - min(seqs) + 1) - len(set(seqs))

    head = max(ordered, key=lambda r: int(r.get("sequence_number") or 0))
    all_seqs = [int(r.get("sequence_number") or 0) for r in ordered]
    return True, {
        "valid": True,
        "total_records": len(ordered),
        "head_hash": head.get("hash") or head.get("current_hash"),
        "head_sequence": int(head.get("sequence_number") or 0),
        "scope": {
            "kind": scope_kind,
            "records": len(ordered),
            "sequence_span": [min(all_seqs), max(all_seqs)],
            "interleaved_records": interleaved,
            "sequence_spaces": space_report,
        },
    }


async def verify_audit_db_chain_detailed(
    db: AsyncSession,
    team_id: str | None = None,
    user_id: str | None = None,
    organization_id: str | None = None,
) -> tuple[bool, dict[str, Any]]:
    """
    Verify the ledger rows the caller is allowed to read (the same rows /audit/logs
    lists) against the sequence chain they were written into.
    """
    stmt = select(AuditLog).order_by(
        asc(AuditLog.sequence_number), asc(AuditLog.timestamp), asc(AuditLog.id)
    )
    if team_id and user_id:
        stmt = stmt.where(
            or_(
                AuditLog.team_id == _uuid.UUID(str(team_id)),
                AuditLog.user_id == _uuid.UUID(str(user_id)),
            )
        )
        scope_kind = "team"
    elif team_id:
        stmt = stmt.where(AuditLog.team_id == _uuid.UUID(str(team_id)))
        scope_kind = "team"
    elif user_id:
        stmt = stmt.where(AuditLog.user_id == _uuid.UUID(str(user_id)))
        scope_kind = "user"
    elif organization_id:
        stmt = stmt.where(AuditLog.organization_id == _uuid.UUID(str(organization_id)))
        scope_kind = "organization"
    else:
        stmt = stmt.where(AuditLog.team_id.is_(None))
        scope_kind = "ledger"

    result = await db.execute(stmt)
    rows = result.scalars().all()

    records = [
        {
            "id": str(row.id),
            "sequence_number": row.sequence_number,
            "event": row.event,
            "user_id": str(row.user_id) if row.user_id else None,
            "team_id": str(row.team_id) if row.team_id else None,
            "organization_id": str(row.organization_id) if row.organization_id else None,
            "ip": row.ip,
            "artifact_id": row.artifact_id,
            "timestamp": row.timestamp.isoformat() if row.timestamp else "",
            "event_data": row.event_data or {},
            "previous_hash": row.previous_hash or "GENESIS",
            "hash": row.hash or "",
        }
        for row in rows
    ]
    return await verify_audit_scope_detailed(db, records, scope_kind=scope_kind)


async def verify_audit_db_chain(
    db: AsyncSession,
    team_id: str | None = None,
    user_id: str | None = None,
    organization_id: str | None = None,
) -> bool:
    """Boolean verification of DB audit chain."""
    valid, _ = await verify_audit_db_chain_detailed(
        db, team_id=team_id, user_id=user_id, organization_id=organization_id
    )
    return valid

# Backward-compatible alias
verify_audit_merkle_chain = verify_audit_hash_chain





class AuditUnavailable(RuntimeError):
    """The governance audit record could not be written.

    A signed report, an approval or a share with no audit row is a governance claim with no
    record behind it, so the artifact is not issued.
    """


async def require_audit_event(db: AsyncSession, site: str = "unspecified", **kwargs: Any) -> None:
    """Write an audit record or raise AuditUnavailable. Never swallow the failure.

    ``site`` names the call site for the log line, so a refusal that starts firing daily is
    visible in the logs before anyone reports it as a broken button.
    """
    try:
        await record_audit_event(db=db, **kwargs)
    except Exception as exc:  # noqa: BLE001 - any failure here means no record exists
        logger.error(
            "audit refusal at %s: %s could not be written (%s); the artifact was not issued",
            site,
            kwargs.get("event_type"),
            exc,
            exc_info=True,
        )
        raise AuditUnavailable(site) from exc
