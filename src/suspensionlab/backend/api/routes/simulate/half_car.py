import asyncio
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import logging
import numpy as np

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import verify_api_key, require_permission, require_plan
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.core.compute_governance import (
    SYNC_SOLVE_DEADLINE_S,
    SYNC_SOLVE_TOO_HEAVY,
    assert_simulation_quota,
    assert_user_concurrency,
    bounded_run,
    record_simulation_usage,
)
from suspensionlab.shared.models import HalfCarSimulateRequest, PlanTier
from suspensionlab.physics.half_car import HalfCarParams, RoadProfile
# HD wrapper: same frozen physics, duration-aware aligned trace decimation.
from suspensionlab.physics.trace_pipelines import run_half_car_analysis_hd
from typing import Any

router = APIRouter(dependencies=[Depends(require_plan(PlanTier.PRO))])
logger = logging.getLogger(__name__)

from suspensionlab.backend.workers.unified_worker import _serialize_for_json

def _serialize_numpy(obj):
    return _serialize_for_json(obj)

@router.post("/simulate/half-car")
async def simulate_half_car(
    payload: HalfCarSimulateRequest,
    user: Any = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency)
):
    try:
        await assert_user_concurrency(db, str(user.user_id), getattr(user, "plan", "FREE"))
        # Same as full-car: refuse before the work, charge only once the answer exists, so a
        # solve that runs out of time costs the user nothing.
        await assert_simulation_quota(db, str(user.user_id), str(getattr(user, "plan", "FREE")))
        p = HalfCarParams(**payload.params.model_dump())
        r = RoadProfile(**payload.profile.model_dump())
        raw_res = await bounded_run(
            run_half_car_analysis_hd, p, r, timeout=SYNC_SOLVE_DEADLINE_S, model="half_car"
        )
        res_dict = _serialize_numpy(raw_res)
        await record_simulation_usage(db, str(user.user_id))
        return res_dict
    except HTTPException:
        raise
    except (asyncio.TimeoutError, TimeoutError):
        # bounded_run re-raises asyncio.TimeoutError, which on this interpreter is not the
        # builtin TimeoutError: catching only the builtin sent a real timeout to the generic
        # handler, so a solve that ran out of time was reported as bad parameters.
        # A bound equal to the proxy's own limit is a coin toss, not a guarantee: this route now
        # stops inside the hop and says so, and the run is not charged.
        raise HTTPException(status_code=504, detail=SYNC_SOLVE_TOO_HEAVY)
    except Exception as e:
        logger.exception("Unhandled error in /simulate/half-car: %s", e)
        raise HTTPException(status_code=400, detail="Half-car simulation failed. Check the submitted parameters and try again.")
