"""Standalone calculators for a supplied aero map and mu(Fz) curve (no extrapolation; not wired to the lap engine)."""
from fastapi import APIRouter, Depends

from suspensionlab.backend.security.auth import require_plan
from suspensionlab.backend.services.apexsim_maps import (
    AeroMapRequest, TireLoadRequest, evaluate_aero_map, evaluate_tire_load_sensitivity)
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/apexsim", tags=["ApexSim maps"], dependencies=[Depends(require_plan(PlanTier.PRO))])


@router.post("/aero-map/evaluate", summary="Standalone calculator: evaluate a supplied ride-height aero map (not the lap engine)")
async def aero_map(req: AeroMapRequest):
    return evaluate_aero_map(req)


@router.post("/tire-load-sensitivity", summary="Standalone calculator: axle grip loss on a supplied mu(Fz) curve (not the engine tire model)")
async def tire_load(req: TireLoadRequest):
    return evaluate_tire_load_sensitivity(req)
