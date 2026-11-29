"""POST /prerace/brief: setup sheet, session comparison and ranked recommendations."""
from fastapi import APIRouter, Depends

from suspensionlab.backend.security.auth import require_plan
from suspensionlab.backend.services.prerace_brief import PreRaceBriefRequest, build_brief
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/prerace", tags=["Pre-race"], dependencies=[Depends(require_plan(PlanTier.PRO))])


@router.post("/brief", summary="Pre-race brief from supplied session evidence")
async def prerace_brief(req: PreRaceBriefRequest):
    return build_brief(req)
