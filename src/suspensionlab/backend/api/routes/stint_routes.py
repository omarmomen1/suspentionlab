from fastapi import APIRouter, Depends

from suspensionlab.backend.security.auth import require_plan
from suspensionlab.backend.services.stint_plan import StintRequest, build_stint_plan
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/apexsim", tags=["ApexSim stint"], dependencies=[Depends(require_plan(PlanTier.PRO))])


@router.post("/stint-plan", summary="Stint curve and best one-stop from supplied fuel and tire rates")
async def stint_plan(req: StintRequest):
    return build_stint_plan(req)
