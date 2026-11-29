"""Stateless run sealing and conservation budget checks."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from suspensionlab.backend.security.auth import require_plan
from suspensionlab.backend.services.run_registry import (
    BudgetRequest, RunRecordRequest, build_budget, seal_run, verify_sealed)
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
