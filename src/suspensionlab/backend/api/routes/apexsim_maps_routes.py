"""Aero ride-height map and tire load sensitivity (supplied data only, no extrapolation)."""
from fastapi import APIRouter, Depends

from suspensionlab.backend.security.auth import require_plan
from suspensionlab.backend.services.apexsim_maps import (
    AeroMapRequest, TireLoadRequest, evaluate_aero_map, evaluate_tire_load_sensitivity)
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/apexsim", tags=["ApexSim maps"], dependencies=[Depends(require_plan(PlanTier.PRO))])


@router.post("/aero-map/evaluate", summary="Evaluate a supplied front/rear ride-height aero map")
async def aero_map(req: AeroMapRequest):
    return evaluate_aero_map(req)


@router.post("/tire-load-sensitivity", summary="Axle grip loss from load transfer on a supplied mu(Fz) curve")
async def tire_load(req: TireLoadRequest):
    return evaluate_tire_load_sensitivity(req)
