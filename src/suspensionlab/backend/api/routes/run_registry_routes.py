"""Stateless run sealing and conservation budget checks."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.run_registry import ApexBudgetRecord, ApexRunRecord
from suspensionlab.backend.security.auth import UserContext, verify_api_key

from suspensionlab.backend.security.auth import require_plan
from suspensionlab.backend.services.run_registry import (
    BudgetRequest, CorrelationGateRequest, RunRecordRequest, build_budget, correlation_gate, seal_run,
    seal_budget, verify_sealed)
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/runs", tags=["Run registry"], dependencies=[Depends(require_plan(PlanTier.PRO))])


@router.post("/budget")
async def budget(req: BudgetRequest):
    out = build_budget(req)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out)
    return out


@router.post("/seal")
async def seal(req: RunRecordRequest):
    out = seal_run(req)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out)
    return out


@router.post("/verify")
async def verify(body: Dict[str, Any]):
    rec, digest = body.get("record"), body.get("sha256")
    if not isinstance(rec, dict) or not isinstance(digest, str):
        raise HTTPException(status_code=422, detail="record (object) and sha256 (string) required")
    try:
        return {"intact": verify_sealed(rec, digest)}
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="record is not canonical JSON")


# ── Persistence (insert-only, tenant scoped) ─────────────────────────────────

def _scope(user: UserContext) -> str:
    return str(user.organization_id or user.user_id)


@router.post("/records", status_code=201)
async def store_record(req: RunRecordRequest, user: UserContext = Depends(verify_api_key),
                       db: AsyncSession = Depends(get_db_dependency)):
    out = seal_run(req)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out)
    scope = _scope(user)
    existing = (await db.execute(select(ApexRunRecord).where(
        ApexRunRecord.scope_key == scope, ApexRunRecord.run_id == req.run_id))).scalar_one_or_none()
    if existing is not None:
        if existing.sha256 == out["sha256"]:
            return {**out, "stored": False, "detail": "identical record already stored"}
        raise HTTPException(status_code=409, detail="run_id already stored with different content; records are immutable")
    db.add(ApexRunRecord(scope_key=scope, run_id=req.run_id, owner_user_id=str(user.user_id),
                         label=out["record"]["label"], sha256=out["sha256"],
                         export_allowed=out["export_allowed_as_result"], record=out["record"]))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="run_id already stored")
    return {**out, "stored": True}


@router.get("/records/{run_id}")
async def get_record(run_id: str, user: UserContext = Depends(verify_api_key),
                     db: AsyncSession = Depends(get_db_dependency)):
    row = (await db.execute(select(ApexRunRecord).where(
        ApexRunRecord.scope_key == _scope(user), ApexRunRecord.run_id == run_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Run record not found.")
    return {"record": row.record, "sha256": row.sha256, "label": row.label,
            "export_allowed_as_result": row.export_allowed,
            "intact": verify_sealed(row.record, row.sha256)}


@router.post("/budgets", status_code=201)
async def store_budget(req: BudgetRequest, user: UserContext = Depends(verify_api_key),
                       db: AsyncSession = Depends(get_db_dependency)):
    out = build_budget(req)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out)
    sealed = seal_budget(out)
    scope = _scope(user)
    existing = (await db.execute(select(ApexBudgetRecord).where(
        ApexBudgetRecord.scope_key == scope, ApexBudgetRecord.run_id == req.run_id,
        ApexBudgetRecord.reference_run_id == req.reference_run_id))).scalar_one_or_none()
    if existing is not None:
        if existing.sha256 == sealed["sha256"]:
            return {**sealed, "stored": False}
        raise HTTPException(status_code=409, detail="budget already stored with different content; records are immutable")
    db.add(ApexBudgetRecord(scope_key=scope, run_id=req.run_id, reference_run_id=req.reference_run_id,
                            owner_user_id=str(user.user_id), delta_s=out["delta_s"],
                            conservation_check_s=out["conservation_check_s"],
                            sha256=sealed["sha256"], budget=out))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="budget already stored")
    return {**sealed, "stored": True}


@router.get("/budgets/{run_id}")
async def get_budgets(run_id: str, user: UserContext = Depends(verify_api_key),
                      db: AsyncSession = Depends(get_db_dependency)):
    rows = (await db.execute(select(ApexBudgetRecord).where(
        ApexBudgetRecord.scope_key == _scope(user), ApexBudgetRecord.run_id == run_id))).scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail="Budget not found.")
    return {"budgets": [{"budget": r.budget, "sha256": r.sha256,
                         "intact": verify_sealed(r.budget, r.sha256)} for r in rows]}


@router.post("/correlation-verdict")
async def correlation_verdict(req: CorrelationGateRequest):
    """PREDICTION vs CORRELATED from a /lap-sim/correlate report plus the two lap times.
    Feed the returned `correlation` object into /runs/seal or /runs/records."""
    return correlation_gate(req)
