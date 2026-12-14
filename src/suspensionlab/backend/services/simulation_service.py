import uuid
import time
import json
import asyncio
try:
    import redis.exceptions
except ImportError:
    class _RedisExceptionsShim:
        RedisError = Exception
        ConnectionError = ConnectionError
        TimeoutError = TimeoutError

    class _RedisModuleShim:
        exceptions = _RedisExceptionsShim

    redis = _RedisModuleShim()  # type: ignore[assignment]

from opentelemetry.propagate import inject
from opentelemetry import trace

try:
    from rq import Retry
except ImportError:
    Retry = None  # type: ignore[assignment,misc]
from sqlalchemy import update, select

from suspensionlab.backend.workers.task_queue import job_queue, priority_job_queue
from suspensionlab.backend.workers.unified_worker import run_job
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.core.errors import RedisUnavailableError
from suspensionlab.backend.security.logging_config import request_id_ctx
from suspensionlab.backend.observability import record_customer_job

from typing import Any


def _is_trial_account(user: Any, plan: Any) -> bool:
    """True when this request is governed by the 7-day evaluation budget.

    The trial row carries the budget, and only a trial account should have it enforced:
    `assert_trial_access` refuses any account that still carries a trial row, and a paid account
    whose row reads CONVERTED has ``is_expired()`` true, so enforcing it for everyone would refuse
    a paying customer for a trial they have already left.
    """
    if bool(getattr(user, "is_trial", False)):
        return True
    return str(plan or getattr(user, "plan", "") or "").upper() == "TRIAL"


class SimulationService:
    """
    Domain service for orchestrating simulations, decoupling the API layer from
    the physics and worker layers (Phase 3 Architecture).
    """

    @staticmethod
    async def enqueue_simulation(
        user_id: str,
        plan: str,
        job_type: str,
        payload: dict,
        db,
        team_id: str | None = None,
        organization_id: str | None = None,
    ) -> str:
        """Enqueues a simulation job and returns the job ID.

        - Propagates team_id and organization_id for multi-tenant telemetry.
        - Enforces per-plan concurrency cap before accepting the job.
        - Records real customer jobs metric by subscription tier.
        - Injects distributed trace context and full 7-tuple log correlation metadata.
        """
        # ── Compute governance (#26) — per-user/per-plan concurrency cap ──
        from suspensionlab.backend.core.compute_governance import assert_user_concurrency
        await assert_user_concurrency(db, user_id, plan)

        # Record real customer compute usage metric (Step 2)
        record_customer_job(plan)

        # Lookup organization_id if not provided
        if not organization_id:
            try:
                user_res = await db.execute(select(User.organization_id).where(User.id == uuid.UUID(str(user_id))))
                org_val = user_res.scalar()
                if org_val:
                    organization_id = str(org_val)
            except Exception:
                pass

        # ── Trial Governance: Enforce 7-day expiration & 50 simulation quota ──
        # This block used to pass a plain dict here. `assert_trial_access` reads ATTRIBUTES
        # (`getattr(user, "user_id")`, `getattr(user, "plan")`), so on a dict every field came
        # back None: the trial lookup returned no row, the "plan says TRIAL but the record is
        # missing" refusal could not fire because the plan read as empty, and the check silently
        # did nothing. A trial account therefore solved without spending an evaluation run and an
        # expired trial was never refused on this path - the route behind the quarter-car page,
        # which is the first page a buyer lands on. Measured on production 14 Dec 2026: an account
        # with two completed solves had `usage_counters` at 6 and its `trials.simulation_run_count`
        # at 0.
        #
        # It is passed the real principal now, and only for a trial account. Scoping matters:
        # `assert_trial_access` refuses any account that still carries a trial row, and a paid
        # account whose row reads CONVERTED has `is_expired()` true - enforcing this for everyone
        # would refuse a paying customer for a trial they have already left.
        if user is not None and _is_trial_account(user, plan):
            from suspensionlab.backend.services.trial_service import TrialService

            trial = await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
            if trial:
                await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

        job_id = str(uuid.uuid4())
        
        # Create Job Record in DB
        new_job = JobRecord(
            id=uuid.UUID(job_id),
            user_id=uuid.UUID(str(user_id)),
            team_id=uuid.UUID(str(team_id)) if team_id else None,
            job_type=job_type,
            status="PENDING",
            params=payload.get("params", {}),
            profile=payload.get("profile", {}),
        )
        db.add(new_job)
        await db.commit()

        # Prime Redis cache for fast polling
        try:
            redis_conn = job_queue.connection
            res_data = {"job_id": job_id, "status": "PENDING", "user_id": user_id, "result": None, "error": None}
            await asyncio.to_thread(redis_conn.setex, f"job_status:{job_id}", 86400, json.dumps(res_data))
        except Exception:
            pass # Non-fatal if cache prime fails

        # Map job type to model family
        model_family_map = {
            "OPTIMIZE_QUARTER": "quarter_car",
            "SIMULATE_QUARTER": "quarter_car",
            "SWEEP_QUARTER": "quarter_car",
            "MONTE_CARLO_QUARTER": "quarter_car",
            "SIMULATE_HALF": "half_car",
            "SIMULATE_FULL": "full_car",
            "SIMULATE_ACTIVE": "active_quarter_car",
            "SIMULATE_HANDLING": "handling",
            "SIMULATE_DURABILITY": "durability",
        }
        model_family = model_family_map.get(job_type, "quarter_car")

        # Capture distributed trace context and full 7-tuple correlation (Step 3 & 4)
        current_span = trace.get_current_span()
        span_ctx = current_span.get_span_context() if current_span else None
        trace_id = format(span_ctx.trace_id, "032x") if (span_ctx and span_ctx.is_valid) else str(uuid.uuid4().hex)
        req_id = request_id_ctx.get()

        correlation_meta = {
            "request_id": req_id,
            "trace_id": trace_id,
            "job_id": job_id,
            "user_id": str(user_id),
            "organization_id": str(organization_id or "-"),
            "team_id": str(team_id or "-"),
            "model_family": model_family,
            "enqueued_at": time.time(),
        }

        trace_carrier = {}
        inject(trace_carrier)
        trace_carrier["correlation"] = correlation_meta
        payload["_correlation"] = correlation_meta

        import os
        redis_url = (os.getenv("REDIS_URL") or "").strip()
        is_serverless = (
            os.getenv("ENVIRONMENT") == "PROD"
            or os.getenv("VERCEL") == "1"
            or not redis_url
        )

        if is_serverless:
            import logging
            logging.getLogger(__name__).info(
                "Serverless runtime detected (ENVIRONMENT=PROD or REDIS_URL unset); executing job %s synchronously", job_id
            )
            from suspensionlab.backend.workers.unified_worker import _run_job_async
            try:
                res = await _run_job_async(job_id, payload, ctx=None, span=current_span, start_time=time.time(), correlation=correlation_meta)
                return job_id
            except Exception as e:
                logging.getLogger(__name__).exception("Synchronous execution failed for job %s: %s", job_id, e)
                return job_id

        from suspensionlab.backend.workers.orchestrator import submit_simulation_job
        try:
            await submit_simulation_job(
                run_job,
                job_id=job_id,
                payload=payload,
                trace_carrier=trace_carrier,
                plan=plan,
                dedicated=(plan == "ENTERPRISE"),
                result_ttl=86400,
                failure_ttl=86400,
                retry=Retry(max=3, interval=[10, 30, 60]),
            )
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("Redis unavailable (%s), executing job %s via bounded compute pool", e, job_id)
            from suspensionlab.backend.core.compute_governance import bounded_run
            loop = asyncio.get_running_loop()
            loop.create_task(bounded_run(run_job, job_id, payload, trace_carrier))
            
        return job_id

    @classmethod
    async def execute_or_enqueue(
        cls,
        user_id: str,
        plan: str,
        job_type: str,
        payload: dict,
        db,
        team_id: str | None = None,
        organization_id: str | None = None,
        user: Any = None,
    ) -> dict:
        """
        Executes ODE solver synchronously on Vercel Serverless (ENVIRONMENT=PROD or REDIS_URL unset)
        and persists the completed SimulationJob directly to PostgreSQL, returning the result inline.
        On distributed architectures with active Redis, enqueues to the worker queue.
        """
        import os
        from suspensionlab.backend.core.compute_governance import assert_user_concurrency
        await assert_user_concurrency(db, user_id, plan)
        record_customer_job(plan)

        if not organization_id:
            try:
                user_res = await db.execute(select(User.organization_id).where(User.id == uuid.UUID(str(user_id))))
                org_val = user_res.scalar()
                if org_val:
                    organization_id = str(org_val)
            except Exception:
                pass

        if user is not None and _is_trial_account(user, plan):
            from suspensionlab.backend.services.trial_service import TrialService

            trial = await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
            if trial:
                await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

        job_id = str(uuid.uuid4())

        new_job = JobRecord(
            id=uuid.UUID(job_id),
            user_id=uuid.UUID(str(user_id)),
            team_id=uuid.UUID(str(team_id)) if team_id else None,
            job_type=job_type,
            status="PENDING",
            params=payload.get("params", {}),
            profile=payload.get("profile", {}),
        )
        db.add(new_job)
        await db.commit()

        model_family_map = {
            "OPTIMIZE_QUARTER": "quarter_car",
            "SIMULATE_QUARTER": "quarter_car",
            "SWEEP_QUARTER": "quarter_car",
            "MONTE_CARLO_QUARTER": "quarter_car",
            "SIMULATE_HALF": "half_car",
            "SIMULATE_FULL": "full_car",
            "SIMULATE_ACTIVE": "active_quarter_car",
            "SIMULATE_HANDLING": "handling",
            "SIMULATE_DURABILITY": "durability",
        }
        model_family = model_family_map.get(job_type, "quarter_car")

        current_span = trace.get_current_span()
        span_ctx = current_span.get_span_context() if current_span else None
        trace_id = format(span_ctx.trace_id, "032x") if (span_ctx and span_ctx.is_valid) else str(uuid.uuid4().hex)
        req_id = request_id_ctx.get()

        correlation_meta = {
            "request_id": req_id,
            "trace_id": trace_id,
            "job_id": job_id,
            "user_id": str(user_id),
            "organization_id": str(organization_id or "-"),
            "team_id": str(team_id or "-"),
            "model_family": model_family,
            "enqueued_at": time.time(),
        }

        trace_carrier = {}
        inject(trace_carrier)
        trace_carrier["correlation"] = correlation_meta
        payload["_correlation"] = correlation_meta

        redis_url = (os.getenv("REDIS_URL") or "").strip()
        is_serverless = (
            os.getenv("ENVIRONMENT") == "PROD"
            or os.getenv("VERCEL") == "1"
            or not redis_url
        )

        if is_serverless:
            import logging
            logging.getLogger(__name__).info(
                "Executing simulation job %s synchronously in serverless context", job_id
            )
            from suspensionlab.backend.workers.unified_worker import _run_job_async
            try:
                result = await _run_job_async(
                    job_id=job_id,
                    payload=payload,
                    ctx=None,
                    span=current_span,
                    start_time=time.time(),
                    correlation=correlation_meta,
                )
                return {
                    "job_id": job_id,
                    "status": "COMPLETED",
                    "result": result,
                    "error": None,
                }
            except Exception as e:
                logging.getLogger(__name__).exception("Synchronous execution failed for job %s: %s", job_id, e)
                return {
                    "job_id": job_id,
                    "status": "FAILED",
                    "result": None,
                    "error": str(e),
                }

        from suspensionlab.backend.workers.orchestrator import submit_simulation_job
        try:
            await submit_simulation_job(
                run_job,
                job_id=job_id,
                payload=payload,
                trace_carrier=trace_carrier,
                plan=plan,
                dedicated=(plan == "ENTERPRISE"),
                result_ttl=86400,
                failure_ttl=86400,
                retry=Retry(max=3, interval=[10, 30, 60]),
            )
        except Exception as e:
            from suspensionlab.backend.core.compute_governance import bounded_run
            loop = asyncio.get_running_loop()
            loop.create_task(bounded_run(run_job, job_id, payload, trace_carrier))

        return {
            "job_id": job_id,
            "status": "PENDING",
            "result": None,
            "error": None,
        }
