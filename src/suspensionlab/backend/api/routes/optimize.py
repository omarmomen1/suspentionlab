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
@router.post("/auto-tune")
async def auto_tune_suspension(
    req: OptimizeRequest,
    user: UserContext = Depends(require_permission(Permission.SIMULATION_RUN)),
    gate=Depends(solver_gate),
):
    """Synchronous quarter-car Auto-Tune: a bounded search on the number the page reports.

    The objective is ISO 2631-1 Wk-weighted RMS body acceleration, evaluated over the road
    profile *and the duration the page is showing*, because that is the number the page puts
    in front of the reader. Nothing else is in it: no distance to a target that exists only
    inside the optimiser, and no penalty terms.

    The physical limits are bounds on the search. The spring rate and the damper are searched
    in normalised coordinates inside their boxes, and the travel limit is enforced by
    construction rather than by a penalty: at each spring rate the damper is searched as a
    fraction of the range between the smallest damper that keeps peak travel inside the limit
    and the top of the damper box, so every point L-BFGS-B is shown is feasible. A penalty is
    what let the previous implementation report success from all three starts while one of
    them landed 3.6x worse than another: a constrained optimum sitting on two constraints at
    once is exactly where L-BFGS-B stalls, and the penalty is what it stalls on.

    Three starts are run, the best point across them is the answer, and the response names the
    start it came from. A run that does not converge still reports the best point it reached,
    under its own names, with the same number the page would show for that setup.
    """
    import asyncio
    import math

    import numpy as np
    from scipy.optimize import minimize
    from suspensionlab.physics.quarter_car import (
        QuarterCarParams, RoadProfile, run_quarter_car_analysis
    )

    class ModelEvaluationError(RuntimeError):
        """A candidate point could not be evaluated by the suspension model."""

    # How long a road profile Auto-Tune will search over. The search costs a few hundred
    # quarter-car solves (266 measured on a 5 s step profile, 35 on a 5 s sine), each of which
    # costs about 0.13 s at 5 s of simulated time and 0.17 s at 60 s. This route answers inside
    # the HTTP request, so the profile length is bounded rather than left to a gateway to cut:
    # 20 s of profile is about 38 s of work on the development machine, and the cap leaves room
    # for a small instance running three times slower. A longer profile is refused up front,
    # with the cap named, instead of running for minutes and then failing.
    MAX_PROFILE_DURATION_S = 20.0

    if float(req.profile.duration) > MAX_PROFILE_DURATION_S:
        return {
            "status": "failed",
            "failure_type": "profile_too_long",
            "message": (
                f"Auto-Tune searches a few hundred quarter-car solves per request and has to "
                f"answer inside the API's response limit, so it accepts road profiles up to "
                f"{MAX_PROFILE_DURATION_S:g} s. This profile is {float(req.profile.duration):g} s. "
                f"Run the solver on this profile, or shorten it to {MAX_PROFILE_DURATION_S:g} s "
                f"or less, and try again."
            ),
            "max_profile_duration_s": MAX_PROFILE_DURATION_S,
        }

    # The box Auto-Tune searches. Both are handed to L-BFGS-B as bounds.
    ks_lo, ks_hi = 5_000.0, 200_000.0
    c_lo, c_hi = 500.0, 20_000.0
    travel_limit = float(req.max_travel)

    def evaluate(ks: float, c: float):
        """(the number the page reports, peak suspension travel) at one point."""
        try:
            params = QuarterCarParams(
                m_s=req.params.m_s,
                m_u=req.params.m_u,
                k_s=ks,
                c=c,
                k_t=req.params.k_t,
                MR=req.params.MR,
                c_t=req.params.c_t,
            )
            profile = RoadProfile(
                profile_type=req.profile.profile_type,
                iso_class=getattr(req.profile, "iso_class", "A"),
                amplitude=req.profile.amplitude,
                frequency=req.profile.frequency,
                # The page's own duration. The objective is the number the page reports, and
                # that number is an RMS over this window, so a shorter window would be a
                # different number - it would optimise something the page never shows.
                duration=req.profile.duration,
                speed_mps=getattr(req.profile, "speed_mps", 20.0),
            )
            result = run_quarter_car_analysis(params, profile)
        except Exception as exc:
            raise ModelEvaluationError(
                f"Model could not evaluate this point: {exc}"
            ) from exc
        return float(result.rms_body_accel_wk), float(result.peak_susp_travel)

    # Reporting tolerance for "this point sits on a bound". It is not a solver tolerance and it
    # decides no verdict: it only decides how a point that came back is described.
    _REL = 1e-6

    floors: dict = {}

    def damper_floor(ks: float):
        """Smallest damper in the box that keeps peak travel inside the limit at this rate.

        Peak travel falls as the damper rate rises at a fixed spring rate, so the dampers that
        hold the limit form an interval [floor, c_hi]. Returns None when even the top of the
        damper box cannot hold the limit at this spring rate, which makes that rate
        unreachable rather than expensive.
        """
        key = round(ks / 50.0)
        if key in floors:
            return floors[key]

        t_lo = evaluate(ks, c_lo)[1]
        if t_lo <= travel_limit:
            floors[key] = c_lo
            return c_lo
        t_hi = evaluate(ks, c_hi)[1]
        if t_hi > travel_limit:
            floors[key] = None
            return None

        lo, hi = c_lo, c_hi
        # Warm start from the nearest spring rate already solved: the floor moves smoothly with
        # the spring rate, so this usually leaves one or two secant steps instead of six.
        nearest = None
        for known_ks, known_floor in floors.items():
            if known_floor is None:
                continue
            if nearest is None or abs(math.log(known_ks) - math.log(ks)) < abs(
                math.log(nearest[0]) - math.log(ks)
            ):
                nearest = (known_ks, known_floor)
        if nearest is not None:
            t_guess = evaluate(ks, nearest[1])[1]
            if t_guess > travel_limit:
                lo, t_lo = nearest[1], t_guess
            else:
                hi, t_hi = nearest[1], t_guess

        for _ in range(6):
            if hi - lo <= 0.02 * hi:
                break
            fraction = (t_lo - travel_limit) / (t_lo - t_hi) if t_lo != t_hi else 0.5
            fraction = min(max(fraction, 0.1), 0.9)
            mid = math.exp(math.log(lo) + fraction * (math.log(hi) - math.log(lo)))
            if not lo < mid < hi:
                mid = 0.5 * (lo + hi)
            t_mid = evaluate(ks, mid)[1]
            if t_mid > travel_limit:
                lo, t_lo = mid, t_mid
            else:
                hi, t_hi = mid, t_mid

        # `hi` is the smallest damper known to hold the limit, so the reported point is
        # feasible by construction even where the secant stopped short of the exact boundary.
        floors[key] = hi
        return hi

    def to_physical(u):
        """Search coordinates in [0, 1]^2 -> (spring rate, damper), always inside the limits."""
        ks = ks_lo + float(u[0]) * (ks_hi - ks_lo)
        floor = damper_floor(ks)
        if floor is None:
            # No damper in the box holds the travel limit at this spring rate. The search still
            # has to be able to evaluate the point; the response says the limit was missed.
            return ks, c_hi
        return ks, floor + float(u[1]) * (c_hi - floor)

    def objective(u) -> float:
        ks, c = to_physical(u)
        return evaluate(ks, c)[0]

    def to_search(ks: float, c: float):
        ks = min(max(float(ks), ks_lo), ks_hi)
        floor = damper_floor(ks)
        if floor is None:
            floor = c_hi
        span = c_hi - floor
        u1 = 0.0 if span <= 0 else min(max((float(c) - floor) / span, 0.0), 1.0)
        return np.array([(ks - ks_lo) / (ks_hi - ks_lo), u1], dtype=float)

    def bound_hits_at(ks: float, c: float) -> dict:
        """Which limits the answer sits on: the box, or the travel limit through the damper."""
        hits = {}
        if ks <= ks_lo + _REL * (ks_hi - ks_lo):
            hits["k_s"] = "lower"
        elif ks >= ks_hi - _REL * (ks_hi - ks_lo):
            hits["k_s"] = "upper"
        floor = damper_floor(ks)
        if floor is not None and c <= floor + 1e-3 * (c_hi - floor):
            hits["c"] = "lower"
        elif c >= c_hi - _REL * (c_hi - c_lo):
            hits["c"] = "upper"
        return hits

    def moved_from_start(point, start) -> bool:
        """Whether a run came back with anything other than where it started."""
        return any(abs(float(a) - float(b)) > _REL for a, b in zip(point, start))

    try:
        starts = [
            ("your setup", to_search(req.params.k_s, req.params.c)),
            ("the softest spring in the range", np.array([0.0, 0.0], dtype=float)),
            ("the stiffest spring at the top of the damper range", np.array([1.0, 1.0], dtype=float)),
        ]

        start_rms, start_travel = evaluate(req.params.k_s, req.params.c)

        runs = []
        for label, u0 in starts:
            res = await asyncio.to_thread(
                minimize,
                objective,
                u0,
                method="L-BFGS-B",
                bounds=[(0.0, 1.0), (0.0, 1.0)],
                options={"maxiter": 300, "ftol": 1e-5, "gtol": 1e-4},
            )
            ks, c = to_physical(res.x)
            # The number is re-evaluated at the point that came back, in the same units and
            # over the same window the page uses, rather than reported from the optimiser's
            # own internal cost.
            reported, travel = evaluate(ks, c)
            runs.append(
                {
                    "label": label,
                    "converged": bool(res.success),
                    "iterations": int(getattr(res, "nit", 0) or 0),
                    "stop_reason": str(getattr(res, "message", "") or ""),
                    "moved": moved_from_start(res.x, u0),
                    "ks": ks,
                    "c": c,
                    "reported_rms": reported,
                    "peak_susp_travel": travel,
                }
            )
    except ModelEvaluationError as exc:
        return {
            "status": "failed",
            "failure_type": "evaluation_failed",
            "message": str(exc),
        }

    # The best point across the starts is the answer, so a start that fell into a local minimum
    # can never be reported while another start found a better number.
    winner = min(runs, key=lambda run: run["reported_rms"])
    improved = winner["reported_rms"] < start_rms
    answer = winner
    if not improved and start_travel <= travel_limit and ks_lo <= float(req.params.k_s) <= ks_hi:
        # Nothing the search found reports a better number than the setup the caller already
        # has, and that setup is inside the box and inside the travel limit, so it is the best
        # point anyone evaluated: it stays the answer.
        answer = {
            "label": "your setup",
            "converged": winner["converged"],
            "iterations": winner["iterations"],
            "stop_reason": winner["stop_reason"],
            "moved": False,
            "ks": float(req.params.k_s),
            "c": float(req.params.c),
            "reported_rms": start_rms,
            "peak_susp_travel": start_travel,
        }

    # The damper floor is cached per rounded spring rate, so the point that came back can sit a
    # hair inside the travel limit at its own exact spring rate. Nudge the damper up until the
    # point the response describes is the point that holds the limit, and re-evaluate the number
    # there, so the answer that leaves here is inside the limit it claims.
    for _ in range(8):
        if answer["peak_susp_travel"] <= travel_limit:
            break
        answer["c"] = answer["c"] * 1.01 + 1.0
        answer["reported_rms"], answer["peak_susp_travel"] = evaluate(answer["ks"], answer["c"])

    hits = bound_hits_at(answer["ks"], answer["c"])
    payload = {
        "objective": "rms_body_accel_wk",
        "reported_rms": answer["reported_rms"],
        "start_rms": start_rms,
        "start_peak_susp_travel": start_travel,
        "improved": improved,
        "no_improvement": not improved,
        "peak_susp_travel": answer["peak_susp_travel"],
        "travel_limit": travel_limit,
        "travel_within_limit": answer["peak_susp_travel"] <= travel_limit,
        "bound_hits": hits,
        "best_start": answer["label"],
        "starts": [
            {
                "label": run["label"],
                "converged": run["converged"],
                "iterations": run["iterations"],
                "reported_rms": run["reported_rms"],
                "optimal_ks": run["ks"],
                "optimal_c": run["c"],
                "peak_susp_travel": run["peak_susp_travel"],
            }
            for run in runs
        ],
    }

    if hits:
        where = ", ".join(f"{name} at its {side} bound" for name, side in hits.items())
        payload["bound_note"] = (
            f"The optimum sits on the box bound ({where}), so the best point inside the range "
            "Auto-Tune searches may not be the best point overall."
        )
        floor = damper_floor(answer["ks"])
        if hits.get("c") == "lower" and floor is not None and floor > c_lo:
            payload["bound_note"] = (
                "The optimum sits on the travel limit: peak suspension travel is held at "
                f"{travel_limit:g} m by a damper of {answer['c']:.0f} Ns/m, which is the "
                "smallest damper the search may use at this spring rate. A setup outside the "
                "limit would report a lower number, and this one does not go there."
            )

    if not winner["converged"]:
        payload.update(
            {
                "status": "failed",
                "failure_type": "not_converged",
                "iterations": winner["iterations"],
                "best_ks_reached": winner["ks"],
                "best_c_reached": winner["c"],
                "message": (
                    f"Optimisation stopped after {winner['iterations']} iterations without "
                    f"converging: {winner['stop_reason'].rstrip('.')}. The best point reached reports "
                    f"{winner['reported_rms']:.4f} m/s2 Wk-weighted RMS body acceleration."
                ),
            }
        )
        return payload

    payload.update(
        {
            "optimal_ks": answer["ks"],
            "optimal_c": answer["c"],
            "iterations": answer["iterations"],
        }
    )

    if not improved:
        payload["status"] = "no_improvement"
        already_there = (
            abs(answer["ks"] - float(req.params.k_s)) <= _REL * (ks_hi - ks_lo)
            and abs(answer["c"] - float(req.params.c)) <= _REL * (c_hi - c_lo)
        )
        if already_there:
            payload["reason"] = (
                "the optimiser converged without moving from the starting spring rate and "
                "damper, so the start is already at the optimum for this model"
            )
        else:
            payload["reason"] = (
                f"the best point the search found reports {winner['reported_rms']:.4f}, which "
                f"is not better than the {start_rms:.4f} your setup already reports"
            )
        payload["message"] = (
            f"No improvement proposed: the best point found reports "
            f"{answer['reported_rms']:.4f} m/s2 Wk-weighted RMS body acceleration, against "
            f"{start_rms:.4f} where you started."
        )
        if payload.get("bound_note"):
            payload["message"] += " " + payload["bound_note"]
        return payload

    payload["status"] = "success"
    payload["message"] = (
        f"Converged in {answer['iterations']} iterations. RMS body accel (Wk): "
        f"{answer['reported_rms']:.4f} m/s2, from {start_rms:.4f} where you started."
    )
    if payload.get("bound_note"):
        payload["message"] += " " + payload["bound_note"]
    return payload
