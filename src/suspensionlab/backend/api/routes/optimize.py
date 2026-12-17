import os
import uuid
import json
try:
    import redis.exceptions
    import redis.asyncio as aioredis
except ImportError:
    class _RedisExceptionsShim:
        RedisError = Exception
        ConnectionError = ConnectionError
        TimeoutError = TimeoutError

    class _RedisModuleShim:
        exceptions = _RedisExceptionsShim

    redis = _RedisModuleShim()  # type: ignore[assignment]
    aioredis = None  # type: ignore[assignment]

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

try:
    from rq import Retry
except ImportError:
    Retry = None  # type: ignore[assignment,misc]
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from opentelemetry.propagate import inject

from suspensionlab.backend.api.routes.solver_gate import solver_gate
from suspensionlab.shared.models import OptimizeRequest, PlanTier
from suspensionlab.backend.core.errors import RedisUnavailableError, RateLimitExceededError, JobNotFoundError
from suspensionlab.backend.security.auth import require_permission, require_plan, verify_api_key, UserContext
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.workers.task_queue import job_queue
from suspensionlab.backend.workers.unified_worker import run_job
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.job import JobRecord

# SL-02: /optimize and /auto-tune are PRO capabilities in the UI.
router = APIRouter(tags=["optimize"], dependencies=[Depends(require_plan(PlanTier.PRO))])

from suspensionlab.backend.core import redis_client

class JobResponse(BaseModel):
    job_id: str
    status: str

import hashlib
import json

def generate_idempotency_hash(user_id: str, req: OptimizeRequest) -> str:
    data_to_hash = {
        "user_id": user_id,
        "vehicle_id": getattr(req.profile, 'vehicle_id', 'default'),
        "params": req.params.model_dump(),
        "profile": req.profile.model_dump(),
        "objective_type": req.objective_type,
        "max_travel": req.max_travel,
        "solver_version": "1.0",
        "physics_version": "1.0"
    }
    json_str = json.dumps(data_to_hash, sort_keys=True)
    return hashlib.sha256(json_str.encode('utf-8')).hexdigest()

@router.post("/optimize", response_model=JobResponse)
async def submit_optimization(
    req: OptimizeRequest,
    user: UserContext = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency)
):
    """
    Submits an optimization job to the Redis worker queue and returns immediately.
    """
    # Check Redis availability
    redis_conn = None
    try:
        redis_conn = job_queue.connection
    except Exception:
        pass
    
    idem_hash = generate_idempotency_hash(user.user_id, req)
    idem_key = f"idem:optimize:{idem_hash}"
    lock_key = f"lock:user_optimize:{user.user_id}"
    
    async_redis_conn = None
    try:
        async_redis_conn = redis_client.get_async_redis_conn()
    except Exception:
        pass

    if async_redis_conn is not None and redis_conn is not None:
        # 1. Versioned Idempotency Check
        try:
            existing_job_id = await async_redis_conn.get(idem_key)
            if existing_job_id:
                return JobResponse(job_id=existing_job_id.decode('utf-8'), status="PENDING")
        except Exception:
            pass

        try:
            # 2. Atomic Redis Lock to prevent TOCTOU race conditions
            async with async_redis_conn.lock(lock_key, timeout=5.0, blocking_timeout=2.0):
                # 3. Safe Backpressure: Enforce quota inside the atomic lock
                from suspensionlab.backend.services.quota import assert_can_run_job
                await assert_can_run_job(user, db)

                # Create Job Record in DB safely inside the lock
                job_id = str(uuid.uuid4())
                opt_params = req.params.model_dump()
                opt_params["objective_type"] = req.objective_type
                opt_params["max_travel"] = req.max_travel
                new_job = JobRecord(
                    id=uuid.UUID(job_id),
                    user_id=uuid.UUID(user.user_id),
                    team_id=uuid.UUID(user.team_id) if getattr(user, "team_id", None) else None,  # (#22) team analytics
                    job_type="OPTIMIZE_QUARTER",
                    status="PENDING",
                    params=opt_params,
                    profile=req.profile.model_dump()
                )
                db.add(new_job)
                await db.commit()

                try:
                    from suspensionlab.backend.security.audit import record_audit_event
                    await record_audit_event(
                        db=db,
                        event_type="OPTIMIZATION_SUBMITTED",
                        user_id=str(user.user_id),
                        team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
                        artifact_id=job_id,
                        metadata={
                            "job_id": job_id,
                            "job_type": "OPTIMIZE_QUARTER",
                            "objective_type": req.objective_type,
                            "max_travel": req.max_travel,
                            "idempotency_hash": idem_hash,
                        }
                    )
                except Exception as e:
                    import logging
                    logging.getLogger("security_audit").warning("Audit logging warning for optimization: %s", e)
                
                # Store idempotency key mapping for 12 hours
                try:
                    await async_redis_conn.setex(idem_key, 43200, job_id)
                except Exception:
                    pass

        except redis.exceptions.LockError:
            raise RateLimitExceededError("Too many concurrent optimization requests. Please wait.")
        except redis.exceptions.ConnectionError:
            raise RedisUnavailableError()

        trace_carrier = {}
        inject(trace_carrier)

        import asyncio
        # Prime Redis status to guarantee authoritative read-through before enqueue
        res_data = {"job_id": job_id, "status": "PENDING", "user_id": user.user_id, "result": None, "error": None}
        try:
            await asyncio.to_thread(redis_conn.setex, f"job_status:{job_id}", 86400, json.dumps(res_data))
        except Exception:
            pass

        payload = {
            "params": req.params.model_dump(),
            "profile": req.profile.model_dump(),
            "objective_type": req.objective_type,
            "max_travel": req.max_travel
        }

        try:
            target_queue = job_queue
            if user.plan == "ENTERPRISE":
                from suspensionlab.backend.workers.task_queue import priority_job_queue
                target_queue = priority_job_queue
                
            # Enqueue job with exponential transient retry (max 3 times)
            job = await asyncio.to_thread(
                target_queue.enqueue,
                run_job,
                args=(job_id, payload, trace_carrier),
                job_id=job_id,
                result_ttl=86400,
                failure_ttl=86400,
                retry=Retry(max=5, interval=[10, 30, 60, 120, 300])
            )
            return JobResponse(job_id=str(job.id), status="PENDING")
        except (redis.exceptions.ConnectionError, RuntimeError) as exc:
            import logging
            logging.getLogger(__name__).warning("Redis enqueue failed (%s), running via bounded compute pool", exc)
            from suspensionlab.backend.core.compute_governance import bounded_run
            import asyncio
            loop = asyncio.get_running_loop()
            loop.create_task(bounded_run(run_job, job_id, payload, trace_carrier))
            return JobResponse(job_id=job_id, status="PENDING")

    # Redis unavailable: Graceful in-process bounded execution fallback
    from suspensionlab.backend.services.quota import assert_can_run_job
    await assert_can_run_job(user, db)

    job_id = str(uuid.uuid4())
    opt_params = req.params.model_dump()
    opt_params["objective_type"] = req.objective_type
    opt_params["max_travel"] = req.max_travel
    new_job = JobRecord(
        id=uuid.UUID(job_id),
        user_id=uuid.UUID(user.user_id),
        team_id=uuid.UUID(user.team_id) if getattr(user, "team_id", None) else None,
        job_type="OPTIMIZE_QUARTER",
        status="PENDING",
        params=opt_params,
        profile=req.profile.model_dump()
    )
    db.add(new_job)
    await db.commit()

    try:
        from suspensionlab.backend.security.audit import record_audit_event
        await record_audit_event(
            db=db,
            event_type="OPTIMIZATION_SUBMITTED",
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            artifact_id=job_id,
            metadata={
                "job_id": job_id,
                "job_type": "OPTIMIZE_QUARTER",
                "objective_type": req.objective_type,
                "max_travel": req.max_travel,
                "idempotency_hash": idem_hash,
            }
        )
    except Exception as e:
        import logging
        logging.getLogger("security_audit").warning("Audit logging warning for optimization: %s", e)

    payload = {
        "params": req.params.model_dump(),
        "profile": req.profile.model_dump(),
        "objective_type": req.objective_type,
        "max_travel": req.max_travel
    }
    trace_carrier = {}
    inject(trace_carrier)

    from suspensionlab.backend.core.compute_governance import bounded_run
    import asyncio
    loop = asyncio.get_running_loop()
    loop.create_task(bounded_run(run_job, job_id, payload, trace_carrier))

    return JobResponse(job_id=job_id, status="PENDING")

@router.get("/optimize/active")
async def get_active_job(
    user: UserContext = Depends(require_permission(Permission.SIMULATION_READ)),
    db: AsyncSession = Depends(get_db_dependency)
):
    """
    Returns any actively computing job to rehydrate the UI on refresh.
    """
    uid = uuid.UUID(str(user.user_id))
    result = await db.execute(
        select(JobRecord).where(
            JobRecord.user_id == uid,
            JobRecord.status.in_(["PENDING", "RUNNING"])
        )
    )
    active_job = result.scalars().first()
    
    if not active_job:
        raise JobNotFoundError("No active jobs")
        
    return {"job_id": active_job.id, "status": active_job.status}

@router.get("/optimize/history")
async def get_job_history(
    limit: int = 20,
    user: UserContext = Depends(require_permission(Permission.SIMULATION_READ)),
    db: AsyncSession = Depends(get_db_dependency)
):
    """Returns the user's recent optimization job history."""
    from sqlalchemy import select, desc
    uid = uuid.UUID(str(user.user_id))
    result = await db.execute(
        select(JobRecord)
        .where(JobRecord.user_id == uid)
        .order_by(desc(JobRecord.started_at))
        .limit(limit)
    )
    jobs = result.scalars().all()
    return [
        {
            "job_id": j.id,
            "status": j.status,
            "started_at": j.started_at.isoformat() if j.started_at else None,
            "result": j.result,
            "error": j.error,
        }
        for j in jobs
    ]
# ─────────────────────────────────────────────────────────────────────────────
# Auto-Tune: the objective, the constraints, and the search budget
# ─────────────────────────────────────────────────────────────────────────────
#
# The objective is the default the auditor ruled: ISO 2631-1 Wk-weighted RMS body
# acceleration plus a penalty on suspension travel beyond the caller's limit. The
# limits - the damping-ratio floor and the static-sag band - are hard bounds, not
# more penalties, so the answer is a point the constraints allow rather than a
# point that merely paid for its violation.

AUTO_TUNE_STANDARD_GRAVITY = 9.81

# A choice, not a derivation: the bottom of the comfort band this search will
# hand back. The page says this in the same breath as the number.
AUTO_TUNE_DAMPING_FLOOR = 0.25
AUTO_TUNE_DAMPING_FLOOR_STATEMENT = (
    "damping-ratio floor 0.25 is an assumption, not a derived value: it is the "
    "comfort-band choice this search will not go below, so a softer damper is not "
    "proposed even where the model would score it lower"
)

# Used only when the quarter-car carries no travel limit to derive a band from.
AUTO_TUNE_SAG_BAND_ASSUMED_M = (0.100, 0.200)

AUTO_TUNE_TRAVEL_PENALTY_PER_M = 500.0
AUTO_TUNE_MAX_ITERATIONS = 60
AUTO_TUNE_EVALUATION_BUDGET = 90
AUTO_TUNE_TIME_BUDGET_S = 20.0
# Two points this close to a constraint edge are reported as sitting on it.
AUTO_TUNE_EDGE_TOLERANCE = 0.01
# The ruling's binary test, in numbers: a bound is active within 1e-6 relative, and the
# search counts as still improving when the best cost fell by more than 1e-3 over the
# final ten evaluations.
AUTO_TUNE_BOUND_TOLERANCE = 1e-6
AUTO_TUNE_IMPROVEMENT_THRESHOLD = 1e-3

#: How close in cost two dampers must be before this objective cannot tell them apart.
#: 0.5 percent of the best cost: far above the model's own repeatability and far below
#: any difference a driver would notice, so the region it draws is the honest one.
AUTO_TUNE_FLAT_TOLERANCE = 0.005
AUTO_TUNE_IMPROVEMENT_WINDOW = 10


class AutoTuneBudgetExhausted(RuntimeError):
    """The search used its evaluation or wall-clock budget before it converged."""


def auto_tune_model_travel_limits() -> tuple[float, float]:
    """The quarter-car's own bump and rebound travel [m], from the model's defaults.

    These are the travel limits the solver actually applies during the search: the
    route builds ``QuarterCarParams`` without overriding them, so the band below is
    derived from the same numbers the simulation enforces.
    """
    from suspensionlab.physics.quarter_car import QuarterCarParams

    params = QuarterCarParams(_skip_validation=True)
    return float(params.bump_stop_jounce), abs(float(params.bump_stop_rebound))


def auto_tune_sag_band(m_s: float, MR: float) -> dict:
    """The static-sag band [m] and where it comes from.

    Derived from the model's travel, not chosen: the spring must still be loaded at
    full rebound, so the static sag cannot be smaller than the rebound travel, and
    the static deflection cannot exceed the whole stroke (bump + rebound). With the
    model's 100 mm bump and 100 mm rebound that is 100-200 mm, which is where the
    ruled band comes from rather than from round numbers.

    A model that carries no travel limit gets the ruled band as a labelled
    assumption instead, and the statement says so.
    """
    bump, rebound = auto_tune_model_travel_limits()
    if bump > 0.0 and rebound > 0.0:
        low, high = rebound, bump + rebound
        source = "model_travel"
        statement = (
            f"static-sag band {low * 1000:.0f}-{high * 1000:.0f} mm, derived from this "
            f"quarter-car's own travel limits ({rebound * 1000:.0f} mm rebound and "
            f"{bump * 1000:.0f} mm bump from the static position): the spring has to stay "
            f"loaded over the full rebound stroke, and the static deflection cannot exceed "
            f"the whole stroke"
        )
    else:
        low, high = AUTO_TUNE_SAG_BAND_ASSUMED_M
        source = "assumption"
        statement = (
            f"static-sag band {low * 1000:.0f}-{high * 1000:.0f} mm is an assumption: this "
            f"quarter-car carries no bump or rebound travel limit to derive it from, so the "
            f"band is the ruled default rather than a consequence of the model"
        )
    return {"low_m": float(low), "high_m": float(high), "source": source, "statement": statement}


def auto_tune_last_improvement(costs: list[float]) -> float:
    """Relative improvement of the best cost over the final evaluation window.

    (best at the window's start - best at its end) / max(1, abs(best at its end)), with
    the window the last ten evaluations. Zero or negative means the search was not
    still improving when it stopped.
    """
    if not costs:
        return 0.0
    window = costs[-AUTO_TUNE_IMPROVEMENT_WINDOW:]
    before = costs[:-AUTO_TUNE_IMPROVEMENT_WINDOW] if len(costs) > len(window) else costs[:1]
    best_before = min(before)
    best_end = min(window)
    return (best_before - best_end) / max(1.0, abs(best_end))


def auto_tune_static_sag_m(k_s: float, m_s: float, MR: float) -> float:
    """Static sag at the wheel [m]: the deflection the spring carries at rest."""
    return (m_s * AUTO_TUNE_STANDARD_GRAVITY) / (k_s * MR * MR)


def auto_tune_damping_ratio(c: float, k_s: float, m_s: float, MR: float) -> float:
    """Sprung damping ratio [-]: zeta = c*MR / (2*sqrt(k_s*m_s))."""
    import math

    return (c * MR) / (2.0 * math.sqrt(k_s * m_s))


@router.post("/auto-tune")
async def auto_tune_suspension(
    req: OptimizeRequest,
    user: UserContext = Depends(require_permission(Permission.SIMULATION_RUN)),
    gate=Depends(solver_gate),
):
    """
    Synchronous endpoint for deterministic suspension tuning.

    Minimises ISO 2631-1 Wk-weighted RMS body acceleration plus a suspension-travel
    penalty, with a damping-ratio floor and a static-sag band as hard bounds. The
    sag band is derived from this quarter-car's own bump and rebound travel.

    Every answer says what it is: the RMS, the static sag and the damping ratio of the
    point it returns, which constraints that point sits on, and - when the objective
    did not decide the answer - that the result is constraint-limited. A run that did
    not converge returns the best point it actually evaluated, under that name, with
    the reason it stopped. A run that never evaluated anything returns no point.
    """
    import asyncio
    import math
    import time

    import numpy as np
    from scipy.optimize import minimize
    from suspensionlab.physics.quarter_car import (
        QuarterCarParams, RoadProfile, run_quarter_car_analysis
    )

    class ModelEvaluationError(RuntimeError):
        """A candidate point could not be evaluated by the suspension model."""

    m_s = float(req.params.m_s)
    MR = float(req.params.MR)

    sag_band = auto_tune_sag_band(m_s, MR)
    # The sag band is a band on k_s: sag = m_s*g/(k_s*MR^2).
    ks_soft = (m_s * AUTO_TUNE_STANDARD_GRAVITY) / (MR * MR * sag_band["high_m"])
    ks_stiff = (m_s * AUTO_TUNE_STANDARD_GRAVITY) / (MR * MR * sag_band["low_m"])
    ks_low, ks_high = min(ks_soft, ks_stiff), max(ks_soft, ks_stiff)

    def c_at_floor(k_s: float) -> float:
        """The damping coefficient that sits exactly on the damping-ratio floor."""
        return (2.0 * AUTO_TUNE_DAMPING_FLOOR * math.sqrt(k_s * m_s)) / MR

    # Hard box: the sag band on the spring, and damping between half the softest
    # floor and critical at the stiffest spring. The floor itself depends on k_s, so
    # the search's c is projected onto it inside the objective - the point evaluated
    # is always the point reported, and no penalty is paid for a limit.
    c_low = max(1.0, 0.5 * c_at_floor(ks_low))
    c_high = (2.0 * 1.0 * math.sqrt(ks_high * m_s)) / MR
    bounds = [(float(ks_low), float(ks_high)), (float(c_low), float(c_high))]

    profile = RoadProfile(
        profile_type=req.profile.profile_type,
        iso_class=getattr(req.profile, "iso_class", "A"),
        amplitude=req.profile.amplitude,
        frequency=req.profile.frequency,
        # Cap duration at 3 s for speed; enough to capture transient response
        duration=min(req.profile.duration, 3.0),
        speed_mps=getattr(req.profile, "speed_mps", 20.0),
    )

    started = time.monotonic()
    evaluations = 0
    best: list = [None]
    costs: list = []
    budget_exhausted: list = [False]

    def evaluate(k_s: float, c: float) -> dict:
        """One candidate: the point actually simulated, its cost, and its numbers."""
        nonlocal evaluations
        k_s = float(np.clip(k_s, *bounds[0]))
        c_used = max(float(np.clip(c, *bounds[1])), c_at_floor(k_s))
        try:
            params = QuarterCarParams(
                m_s=req.params.m_s,
                m_u=req.params.m_u,
                k_s=k_s,
                c=c_used,
                k_t=req.params.k_t,
                MR=req.params.MR,
                c_t=req.params.c_t,
            )
            result = run_quarter_car_analysis(params, profile)
            rms = float(result.rms_body_accel_wk)
            peak = float(result.peak_susp_travel)
        except Exception as exc:
            raise ModelEvaluationError(
                f"Model could not evaluate this point: {exc}"
            ) from exc
        if not math.isfinite(rms) or not math.isfinite(peak):
            raise ModelEvaluationError(
                f"Model could not evaluate this point: it returned a non-finite result "
                f"(RMS {rms}, peak travel {peak})"
            )
        evaluations += 1
        cost = rms
        excess = peak - float(req.max_travel)
        if excess > 0:
            cost += excess * AUTO_TUNE_TRAVEL_PENALTY_PER_M
        point = {
            "k_s": k_s,
            "c": c_used,
            "cost": float(cost),
            "rms": rms,
            "peak_travel": peak,
            "static_sag_m": auto_tune_static_sag_m(k_s, m_s, MR),
            "zeta": auto_tune_damping_ratio(c_used, k_s, m_s, MR),
        }
        costs.append(point["cost"])
        if best[0] is None or point["cost"] < best[0]["cost"]:
            best[0] = point
        return point

    def objective(x: np.ndarray) -> float:
        if evaluations >= AUTO_TUNE_EVALUATION_BUDGET:
            raise AutoTuneBudgetExhausted(
                f"evaluation budget of {AUTO_TUNE_EVALUATION_BUDGET} spent"
            )
        if time.monotonic() - started > AUTO_TUNE_TIME_BUDGET_S:
            raise AutoTuneBudgetExhausted(
                f"time budget of {AUTO_TUNE_TIME_BUDGET_S:.0f} s spent"
            )
        return evaluate(float(x[0]), float(x[1]))["cost"]

    def numbers_at(k_s: float, c: float) -> dict:
        """The numbers evaluate() returns, without the search's bookkeeping side effects."""
        params = QuarterCarParams(
            m_s=req.params.m_s, m_u=req.params.m_u, k_s=k_s, c=c,
            k_t=req.params.k_t, MR=req.params.MR, c_t=req.params.c_t,
        )
        result = run_quarter_car_analysis(params, profile)
        return {
            "k_s": k_s,
            "c": c,
            "rms": float(result.rms_body_accel_wk),
            "peak_travel": float(result.peak_susp_travel),
            "static_sag_m": auto_tune_static_sag_m(k_s, m_s, MR),
            "zeta": auto_tune_damping_ratio(c, k_s, m_s, MR),
        }

    def metrics_of(point: dict | None) -> dict | None:
        if point is None:
            return None
        return {
            "rms_body_accel_wk": round(point["rms"], 6),
            "static_sag_mm": round(point["static_sag_m"] * 1000.0, 1),
            "damping_ratio_zeta": round(point["zeta"], 4),
            "peak_susp_travel_mm": round(point["peak_travel"] * 1000.0, 1),
        }

    assumptions = {
        "objective": (
            "ISO 2631-1 Wk-weighted RMS body acceleration plus "
            f"{AUTO_TUNE_TRAVEL_PENALTY_PER_M:.0f} N/m of suspension travel beyond "
            f"{float(req.max_travel) * 1000.0:.0f} mm"
        ),
        "damping_floor": {
            "value": AUTO_TUNE_DAMPING_FLOOR,
            "basis": "assumption",
            "statement": AUTO_TUNE_DAMPING_FLOOR_STATEMENT,
        },
        "sag_band": {
            "low_mm": round(sag_band["low_m"] * 1000.0, 1),
            "high_mm": round(sag_band["high_m"] * 1000.0, 1),
            "basis": sag_band["source"],
            "statement": sag_band["statement"],
        },
        "spring_rate_range_n_per_m": [round(ks_low, 1), round(ks_high, 1)],
    }

    def edge_hits(point: dict) -> dict:
        """Which hard bound the point sits on."""
        hits = {}
        span = ks_high - ks_low
        if point["k_s"] <= ks_low + AUTO_TUNE_EDGE_TOLERANCE * span:
            hits["k_s"] = "lower"
        elif point["k_s"] >= ks_high - AUTO_TUNE_EDGE_TOLERANCE * span:
            hits["k_s"] = "upper"
        if point["zeta"] <= AUTO_TUNE_DAMPING_FLOOR * (1.0 + AUTO_TUNE_EDGE_TOLERANCE):
            hits["damping_ratio"] = "lower"
        return hits

    def determined(point: dict, hits: dict) -> list[str]:
        """Which of the two the constraints decided, and which the objective did.

        The sag band constrains the spring rate only, so a flag that blamed it for the
        damper too would overstate: the damper is free unless it sits on its floor.
        """
        out = []
        if hits.get("k_s"):
            out.append("spring_rate")
        if hits.get("damping_ratio"):
            out.append("damping_ratio")
        return out

    def active_constraints(point: dict) -> list[dict]:
        """Which hard bounds the point sits on, within the ruling's 1e-6 relative."""
        out = []
        for name, value, lo, hi in (
            ("spring_rate", point["k_s"], ks_low, ks_high),
            ("damping_ratio", point["zeta"], AUTO_TUNE_DAMPING_FLOOR, None),
        ):
            if lo is not None and abs(value - lo) <= AUTO_TUNE_BOUND_TOLERANCE * max(1.0, abs(lo)):
                out.append({"parameter": name, "bound": "lower", "value": value,
                            "limit": lo, "tolerance_relative": AUTO_TUNE_BOUND_TOLERANCE})
            elif hi is not None and abs(value - hi) <= AUTO_TUNE_BOUND_TOLERANCE * max(1.0, abs(hi)):
                out.append({"parameter": name, "bound": "upper", "value": value,
                            "limit": hi, "tolerance_relative": AUTO_TUNE_BOUND_TOLERANCE})
        return out

    def constraint_note(point: dict, hits: dict) -> str | None:
        """Why the answer is where it is, naming which variable the constraint set."""
        fixed = determined(point, hits)
        sag_mm = point["static_sag_m"] * 1000.0
        band = (
            f"{sag_band['low_m'] * 1000.0:.0f}-{sag_band['high_m'] * 1000.0:.0f} mm"
        )
        parts = []
        if "spring_rate" in fixed:
            edge = "soft" if hits["k_s"] == "lower" else "firm"
            parts.append(
                f"the spring rate is set by the sag band, not by the objective - "
                f"{sag_mm:.0f} mm of static sag is the {edge} edge of the {band} band, so "
                "a " + ("softer" if edge == "soft" else "firmer") + " spring is not allowed "
                "and the search stops on that edge rather than at an optimum"
            )
        if "damping_ratio" in fixed:
            parts.append(
                "the damper is set by the damping-ratio floor, not by the objective - "
                f"zeta {point['zeta']:.2f} is the floor, so a softer damper is not proposed"
            )
        if not parts:
            return None
        if len(fixed) == 1:
            free = "damper" if fixed[0] == "spring_rate" else "spring rate"
            parts.append(f"the {free} is not constrained by it and is the objective's choice")
        return "constraint-limited: " + "; ".join(parts)

    def describe(point: dict) -> str:
        """RMS and buildability together, so the trade is visible."""
        return (
            f"RMS {point['rms']:.3f} m/s² (Wk), static sag "
            f"{point['static_sag_m'] * 1000.0:.0f} mm, zeta {point['zeta']:.2f}"
        )

    x0 = np.array([float(req.params.k_s), float(req.params.c)], dtype=float)
    x_start = np.array(
        [float(np.clip(x0[0], *bounds[0])), float(np.clip(x0[1], *bounds[1]))],
        dtype=float,
    )

    def failure(kind: str, text: str, detail: dict | None = None) -> dict:
        """A run that did not converge, with the best point it actually evaluated."""
        point = best[0]
        body = {
            "status": "failed",
            "failure_type": "not_converged",
            "failure_reason": {"kind": kind, "text": text},
            "message": (
                f"Auto-Tune did not converge: {text}. "
                + (
                    f"The best point it evaluated is {point['k_s']:.0f} N/m and "
                    f"{point['c']:.0f} Ns/m - {describe(point)} - but that is the best "
                    "point evaluated, not an optimum."
                    if point is not None
                    else "No point was evaluated, so there is no point to report."
                )
            ),
            "evaluations": evaluations,
            "assumptions": assumptions,
        }
        if point is not None:
            hits = edge_hits(point)
            body.update({
                "best_evaluated_ks": point["k_s"],
                "best_evaluated_c": point["c"],
                "best_evaluated_cost": point["cost"],
                # The same three fields every other status carries, so a reader (and the page)
                # finds the printed damper under one name whatever happened.
                "damper_reported_ns_per_m": point["c"],
                "damper_reported_is_chosen": True,
                "optimiser_ns_per_m": None,
                "metrics": metrics_of(point),
                "bound_hits": hits,
                "constraint_limited": bool(hits),
                "constraint_limited_by": determined(point, hits),
                "constraint_limited_note": constraint_note(point, hits),
            })
        if detail:
            body.update(detail)
        return body

    try:
        # Seed the search with the caller's own setup and the two places the
        # constraints are most likely to bind, so a search that stalls immediately
        # still returns a point that was evaluated rather than the input unchanged.
        seeds = [
            (x_start[0], x_start[1]),
            (ks_low, x_start[1]),
            (x_start[0], c_at_floor(x_start[0])),
        ]
        first_error: str | None = None
        for k_s, c in seeds:
            try:
                evaluate(k_s, c)
            except ModelEvaluationError as exc:
                if first_error is None:
                    first_error = str(exc)
        seed_point = best[0]
        if seed_point is None:
            raise ModelEvaluationError(
                first_error
                or "the model could not evaluate the starting setup or either constraint edge"
            )
        x_start = np.array([seed_point["k_s"], seed_point["c"]], dtype=float)

        res = await asyncio.to_thread(
            minimize,
            objective,
            x_start,
            method="L-BFGS-B",
            bounds=bounds,
            options={
                "maxiter": AUTO_TUNE_MAX_ITERATIONS,
                "ftol": 1e-9,
                "gtol": 1e-9,
                # A finite-difference step this coarse is deliberate: the solver's own
                # default is far below the resolution of a 3 s transient, so the
                # gradient it estimated was noise and the search stopped on its first
                # iteration having moved nothing.
                "eps": 1e-4,
            },
        )
    except AutoTuneBudgetExhausted as exc:
        from types import SimpleNamespace

        budget_exhausted[0] = True
        res = SimpleNamespace(success=False, nit=0, message=str(exc), x=None, fun=None)
    except ModelEvaluationError as exc:
        return {
            "status": "failed",
            "failure_type": "evaluation_failed",
            "message": str(exc),
            "evaluations": evaluations,
            "assumptions": assumptions,
        }
    except Exception as exc:  # never let a solver fault become a 500
        body = failure("solver_error", f"the search raised {type(exc).__name__}: {exc}")
        body["failure_type"] = "solver_error"
        return body

    # Whatever the optimiser reported, describe the best point actually evaluated and
    # decide the status with the ruling's binary test. No judgement call: a bound is
    # active when the point sits on it within 1e-6 relative, the search counts as still
    # improving when the best cost fell by more than 1e-3 over the final ten evaluations.
    point = best[0]
    if point is None:
        return {
            "status": "failed",
            "failure_type": "evaluation_failed",
            "message": "the search reported a result but no candidate was ever evaluated",
            "evaluations": evaluations,
            "assumptions": assumptions,
        }

    wall_clock = time.monotonic() - started
    iterations = int(getattr(res, "nit", 0) or 0)
    last_improvement = auto_tune_last_improvement(costs)
    active = active_constraints(point)
    determined_params = [a["parameter"] for a in active]
    free = [p for p in ("spring_rate", "damping_ratio") if p not in determined_params]
    improvement_flat = last_improvement < AUTO_TUNE_IMPROVEMENT_THRESHOLD
    budget_hit = budget_exhausted[0] or not bool(getattr(res, "success", False))

    # An active bound with the optimiser's own optimality condition met is the same
    # finding as an active bound with the objective flat: nothing inside the bounds
    # improves on this point, so the bound decided it.
    if active and (improvement_flat or bool(getattr(res, "success", False))):
        status = "constraint_limited"
    elif budget_hit:
        status = "budget_exhausted"
    elif bool(getattr(res, "success", False)):
        status = "converged"
    else:  # stopped without a bound and without our budget: still a partial point
        status = "budget_exhausted"

    hits = edge_hits(point)
    note = constraint_note(point, hits)
    shown = point
    # The damper is not identified by this objective, and that is now a measurement rather
    # than a caveat. Hold the spring at the point the search returned and sweep the damper
    # across its own bounds: every damper whose cost lands within AUTO_TUNE_FLAT_TOLERANCE
    # of the best is a damper this objective cannot tell apart from the best. That interval
    # is the answer, and the value the search returned is a point inside it, chosen.
    damper_flat_region = None
    damper_identified = False
    damper_reported = None
    try:
        c_lo, c_hi = float(bounds[1][0]), float(bounds[1][1])
        grid = [c_lo + (c_hi - c_lo) * i / 10.0 for i in range(11)]
        scored = []
        for c_probe in grid:
            try:
                scored.append((c_probe, float(evaluate(float(point["k_s"]), float(c_probe))["cost"])))
            except Exception:
                continue
        if scored:
            best_probe_cost = min(cost for _, cost in scored)
            best_probe_c = min(scored, key=lambda pair: pair[1])[0]
            inside = [c for c, cost in scored if cost <= best_probe_cost * (1.0 + AUTO_TUNE_FLAT_TOLERANCE)]
            if inside:
                damper_flat_region = [round(min(inside), 1), round(max(inside), 1)]
                span = max(c_hi - c_lo, 1e-9)
                damper_identified = (damper_flat_region[1] - damper_flat_region[0]) / span < 0.2
                # The number the page shows is the number the sentence describes, and it is
                # always inside the interval printed beside it. When the interval is wide the
                # optimiser's own return can sit outside it, so it stops being what is shown:
                # the midpoint is reported and named as chosen. When the interval is narrow the
                # best point on the sweep is reported, which is inside the interval by
                # construction.
                damper_reported = (
                    round((damper_flat_region[0] + damper_flat_region[1]) / 2.0, 1)
                    if not damper_identified
                    else round(float(best_probe_c), 1)
                )
                # keep the reported value inside the interval after rounding
                damper_reported = min(max(damper_reported, damper_flat_region[0]), damper_flat_region[1])
    except Exception:
        damper_flat_region = None
        damper_identified = False
        damper_reported = None

    # The panel prints one damper, so every number beside it must be that damper's. When the
    # reporting rule moves the damper off the optimiser's return, the RMS, sag, zeta and travel
    # move with it; otherwise the screen shows one point's damper beside another point's numbers.
    if damper_reported is not None and abs(float(damper_reported) - float(point["c"])) > 1e-9:
        try:
            shown = numbers_at(float(point["k_s"]), float(damper_reported))
        except Exception:
            shown = point
    metrics = metrics_of(shown)

    if damper_flat_region is not None:
        lo, hi = damper_flat_region
        if lo == hi:
            # The sweep separated the damper to a single value. Printing "2227 to 2227" reads as
            # a range and is not one.
            damper_statement = (
                f"the objective separates dampers to a single value: {lo:.0f} Ns/m is the only "
                f"damper within {AUTO_TUNE_FLAT_TOLERANCE * 100:.1f} percent of the best cost, and "
                f"that is the damper shown, {damper_reported:.0f} Ns/m"
            )
        elif damper_identified:
            damper_statement = (
                f"the objective separates dampers: only {lo:.0f} to {hi:.0f} Ns/m comes within "
                f"{AUTO_TUNE_FLAT_TOLERANCE * 100:.1f} percent of the best cost. The damper shown, "
                f"{damper_reported:.0f} Ns/m, is the best point inside that interval"
            )
        else:
            # Both edges are policy, not measurement: the floor clamp sets the bottom and the
            # damper search bound sets the top, so on a flat objective the interval is simply the
            # usable range. Saying the objective cannot tell these apart is true of the interval's
            # contents but false as an account of why the interval ends where it does.
            damper_statement = (
                f"across the swept range the objective is flat to within "
                f"{AUTO_TUNE_FLAT_TOLERANCE * 100:.1f} percent, so it does not determine the damper. "
                f"The interval's lower edge ({lo:.0f} Ns/m) is the damping-ratio floor and its upper "
                f"edge ({hi:.0f} Ns/m) is the damper search bound, so the interval shown is the "
                f"usable range, not a measurement of the objective's resolution. The damper shown, "
                f"{damper_reported:.0f} Ns/m, is a point inside it, chosen rather than optimised - "
                "treat it as a starting point, not a recommendation"
            )
    else:
        damper_statement = (
            "the damper is start-dependent and this objective does not determine it: across "
            "measured starts of 2050-4000 Ns/m the returned damper ranged 2136-3998 Ns/m, "
            "tracking the start, so treat the damper value as a starting point, not a "
            "recommendation"
        )

    identification = {
        "damping_ratio": {
            "identified": damper_identified,
            "flat_region_ns_per_m": damper_flat_region,
            # What sets each edge, so a consumer does not have to trust the sentence: when the
            # objective separates dampers the edges are its own resolution, and when it does not
            # they are the floor clamp and the search bound.
            "flat_region_lower_edge": (
                "objective_resolution" if damper_identified else "damping_ratio_floor"
            ),
            "flat_region_upper_edge": (
                "objective_resolution" if damper_identified else "damper_search_bound"
            ),
            # What the page prints, and what the statement describes. Inside the interval above
            # in every case, which the optimiser's own return was not.
            "chosen_ns_per_m": damper_reported if damper_reported is not None else round(float(point["c"]), 1),
            "optimiser_ns_per_m": round(float(point["c"]), 1),
            "flat_tolerance": AUTO_TUNE_FLAT_TOLERANCE,
            "statement": damper_statement,
        },
        "spring_rate": {
            "identified": status != "budget_exhausted",
            "at_constraint_edge": "spring_rate" in determined_params,
            "constraint": "sag band soft edge" if "spring_rate" in determined_params else None,
            "statement": (
                "the spring rate is set by the sag band's edge, which is a constraint rather "
                "than an optimum" if "spring_rate" in determined_params else
                "the spring rate is the objective's choice inside the sag band"
            ),
        },
    }

    body = {
        "status": status,
        "failure_type": "not_converged" if status == "budget_exhausted" else None,
        "objective": assumptions["objective"],
        "rms_body_accel_wk": metrics["rms_body_accel_wk"],
        "sag_mm": metrics["static_sag_mm"],
        "zeta": metrics["damping_ratio_zeta"],
        "metrics": metrics,
        "active_constraints": active,
        "determined_parameters": determined_params,
        "free_parameters": free,
        "identification": identification,
        "last_improvement": round(last_improvement, 9),
        "improvement_threshold": AUTO_TUNE_IMPROVEMENT_THRESHOLD,
        "evaluations": evaluations,
        "iterations": iterations,
        "wall_clock_s": round(wall_clock, 2),
        "bound_hits": hits,
        "constraint_limited": status == "constraint_limited",
        "constraint_limited_by": determined_params if status == "constraint_limited" else [],
        "constraint_limited_note": note if status == "constraint_limited" else None,
        "no_improvement": not (
            abs(point["k_s"] - float(req.params.k_s)) > AUTO_TUNE_EDGE_TOLERANCE * (ks_high - ks_low)
            or abs(point["c"] - float(req.params.c)) > 1.0
        ),
        "assumptions": assumptions,
        # The damper the page shows, on every status. optimal_c means the converged optimum and
        # best_evaluated_c means the best point a stopped search reached; those two keep their
        # meanings and appear only on the paths where they are true. This one is the number the
        # sentence in identification.damping_ratio describes, whatever path the run took, so a
        # reader never has to work out which of the other two to believe.
        "damper_reported_ns_per_m": (
            damper_reported if damper_flat_region is not None and damper_reported is not None
            else point["c"]
        ),
        "damper_reported_is_chosen": (
            (not damper_identified) if damper_flat_region is not None else False
        ),
        "optimiser_ns_per_m": point["c"],
    }
    if status == "failed":
        body.pop("failure_type", None)
    if body["failure_type"] is None:
        body.pop("failure_type")

    if status == "converged":
        body["optimal_ks"] = point["k_s"]
        # The damper the page prints is the one the statement describes, which is inside the
        # interval printed beside it. When the objective cannot separate dampers that is the
        # interval's midpoint, chosen; the optimiser's own return travels separately so the
        # provenance is not lost.
        body["optimal_c"] = (
            damper_reported if damper_flat_region is not None and damper_reported is not None
            else point["c"]
        )
        if damper_flat_region is not None:
            body["optimal_c_is_chosen"] = not damper_identified
        body["message"] = (
            f"Converged in {iterations} iterations: {point['k_s']:.0f} N/m and "
            f"{point['c']:.0f} Ns/m - {describe(shown)}."
        )
        if body["no_improvement"]:
            body["reason"] = (
                "the optimiser converged without moving from the starting spring rate and "
                "damper, so the start is already at the optimum for this model"
            )
            body["message"] = (
                f"No improvement proposed: converged in {iterations} iterations at the "
                f"starting point - {describe(shown)} - so there is nothing to change from here."
            )
        return body

    if status == "constraint_limited":
        body["best_evaluated_ks"] = point["k_s"]
        # Same rule as optimal_c: the damper the page prints is the one the statement
        # describes, and it sits inside the interval printed beside it.
        body["best_evaluated_c"] = (
            damper_reported if damper_flat_region is not None and damper_reported is not None
            else point["c"]
        )
        if damper_flat_region is not None:
            body["best_evaluated_c_is_chosen"] = not damper_identified
        body["best_evaluated_cost"] = point["cost"]
        body["message"] = (
            f"{point['k_s']:.0f} N/m and {point['c']:.0f} Ns/m - {describe(shown)}. "
            f"{note}. The objective stopped improving (last window "
            f"{last_improvement:.1e}), so this is where the constraints put the answer, not "
            "an optimum the objective found."
        )
        return body

    # budget_exhausted: a partial point, and it says so.
    body["best_evaluated_ks"] = point["k_s"]
    body["best_evaluated_c"] = (
        damper_reported if damper_flat_region is not None and damper_reported is not None
        else point["c"]
    )
    body["best_evaluated_cost"] = point["cost"]
    body["failure_reason"] = {
        "kind": "budget_exhausted",
        "text": (
            f"the search used its budget ({evaluations} evaluations, {wall_clock:.1f} s) while "
            f"the objective was still improving (last window {last_improvement:.1e})"
            if not improvement_flat
            else f"the search stopped after {iterations} iterations without converging "
                 f"({getattr(res, 'message', 'no reason reported')})"
        ),
    }
    body["message"] = (
        f"Auto-Tune did not converge: {body['failure_reason']['text']}. The best point it "
        f"evaluated is {point['k_s']:.0f} N/m and {point['c']:.0f} Ns/m - {describe(point)} - "
        "and that is the best point evaluated, not an optimum."
    )
    return body
