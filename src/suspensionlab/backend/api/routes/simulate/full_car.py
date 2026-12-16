import asyncio
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import logging
import numpy as np

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.api.route_errors import internal_failure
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
from suspensionlab.shared.models import FullCarSimulateRequest, PlanTier
from suspensionlab.physics.arb_units import full_car_arb_from_wheel_rates
from suspensionlab.physics.full_car import FullCarParams, FourCornerRoadProfile, FullCarDivergedError
# HD wrapper: same frozen physics, duration-aware aligned trace decimation.
from suspensionlab.physics.trace_pipelines import run_full_car_analysis_hd
from suspensionlab.physics.quarter_car import RoadProfile, _road_profile_fn
from typing import Any

router = APIRouter(dependencies=[Depends(require_plan(PlanTier.PRO))])
logger = logging.getLogger(__name__)

from suspensionlab.backend.workers.unified_worker import _serialize_for_json

def _serialize_numpy(obj):
    return _serialize_for_json(obj)

@router.post("/simulate/full-car")
async def simulate_full_car(
    payload: FullCarSimulateRequest,
    user: Any = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency)
):
    try:
        await assert_user_concurrency(db, str(user.user_id), getattr(user, "plan", "FREE"))
        # Refuse before the work, charge after the answer. The run used to be metered here,
        # before the solve, so a solve the proxy cut at 30 s still cost the user a run for an
        # answer they never received.
        await assert_simulation_quota(db, str(user.user_id), str(getattr(user, "plan", "FREE")))
        # The evaluation allowance is a second budget, and this route was not spending it: a
        # TRIAL account solved here without its trial counter moving, so the 50-run evaluation had
        # no ceiling on this page at all. Read the budget before the work - a refusal costs
        # nothing - and record the run only once an answer exists, exactly as the monthly meter
        # beside it does.
        trial_user = None
        if getattr(user, "is_trial", False):
            from suspensionlab.backend.services.trial_service import TrialService

            await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
            trial_user = user
        pdump = payload.params.model_dump()
        # Wave 11 item 1: no silent 30% asymmetry. A default run is symmetric.
        asymmetry = pdump.pop("road_asymmetry", 1.0)
        if "lateral_accel_mps2" in pdump and "lateral_accel_g" not in pdump:
            pdump["lateral_accel_g"] = float(pdump.pop("lateral_accel_mps2")) / 9.81
        else:
            pdump.pop("lateral_accel_mps2", None)
        # The request schema quotes ARB rates at the wheel; FullCarParams wants the differential rate.
        p = FullCarParams(**full_car_arb_from_wheel_rates(pdump))

        base_profile = RoadProfile(**payload.profile.model_dump())
        zr_fn, _ = _road_profile_fn(base_profile)
        dt = 0.002
        time_array = np.arange(0.0, base_profile.duration, dt)

        z_road_f = np.array([float(zr_fn(np.array([t]))[0]) for t in time_array])
        t_delay = p.L / p.speed_mps if p.speed_mps > 0 else 0.0
        z_road_r = np.array([float(zr_fn(np.array([t - t_delay]))[0]) if t - t_delay >= 0 else 0.0 for t in time_array])

        z_road_fr = z_road_f * asymmetry
        z_road_rr = z_road_r * asymmetry

        profile = FourCornerRoadProfile(
            time=time_array,
            z_rfl=z_road_f,
            z_rfr=z_road_fr,
            z_rrl=z_road_r,
            z_rrr=z_road_rr
        )
        raw_res = await bounded_run(
            run_full_car_analysis_hd, p, profile, timeout=SYNC_SOLVE_DEADLINE_S, model="full_car"
        )
        res_dict = _serialize_numpy(raw_res)
        # Wave 11 item 1: echo the excitation actually used so the page can show it.
        # Wave 11 item 2: state where roll and load transfer come from.
        meta = res_dict.get("metadata") if isinstance(res_dict.get("metadata"), dict) else {}
        meta.update({
            "road_asymmetry": float(asymmetry),
            "road_asymmetry_note": "Road asymmetry: {:.2f} (right = {:.0f}% of left)".format(
                float(asymmetry), float(asymmetry) * 100.0
            ),
            "lateral_g_source": "input",
            "lateral_g_model_note": (
                "Ride-and-attitude model: roll and load transfer are computed from the "
                "lateral g you enter here, not solved."
            ),
        })
        res_dict["metadata"] = meta
        res_dict["road_asymmetry"] = float(asymmetry)
        # The answer exists, so this run is charged: once, and only now.
        await record_simulation_usage(db, str(user.user_id))
        # The answer exists, so the evaluation run is spent: once, and only now.
        if trial_user is not None:
            await TrialService.record_trial_usage(db, trial_user, action="simulate", delta=1)
        return res_dict
    except HTTPException:
        raise
    except FullCarDivergedError as e:
        # Numerical blow-up is a property of the submitted parameter set, not a
        # server fault: report a structured 422 instead of an unhandled 500.
        logger.warning("Full-car simulation diverged: %s", e)
        raise HTTPException(
            status_code=422,
            detail={"code": FullCarDivergedError.status, "message": str(e)},
        )
    except (asyncio.TimeoutError, TimeoutError):
        # bounded_run re-raises asyncio.TimeoutError, which on this interpreter is not the
        # builtin TimeoutError: catching only the builtin sent a real timeout to the generic
        # handler, so a solve that ran out of time was reported as bad parameters.
        # Not "timed out": this route stopped itself well inside the proxy's own limit, so the
        # client has an answer it can act on instead of a cut connection. Nothing was charged.
        raise HTTPException(status_code=504, detail=SYNC_SOLVE_TOO_HEAVY)
    except Exception as e:
        logger.exception("Unhandled error in /simulate/full-car: %s", e)
        raise internal_failure(e) from e
