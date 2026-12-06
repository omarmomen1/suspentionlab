"""
backend/core/compute_governance.py
===================================
Compute-plane protection (#25 / #26).

Two mechanisms:

1. `bounded_run()` — runs blocking simulations on a FIXED-SIZE thread pool.
   Unlike bare `asyncio.wait_for(asyncio.to_thread(...))` — which abandons the
   awaitable on timeout while the thread keeps running (unbounded thread
   accumulation → self-inflicted DoS under load) — the pool size caps total
   concurrent computations at MAX_COMPUTE_WORKERS regardless of traffic.
   Timed-out work still occupies a worker slot until it finishes, so overload
   degrades to queueing instead of CPU saturation.

2. `assert_user_concurrency()` — per-plan cap on concurrently PENDING/RUNNING
   jobs per user, enforced at enqueue time:
       FREE        → 1 concurrent job
       PRO         → 4 concurrent jobs
       ENTERPRISE  → 16 concurrent jobs
   Counted from the authoritative jobs table (no Redis release bookkeeping).
"""
from __future__ import annotations

import asyncio
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Any, AsyncGenerator, Callable

from fastapi import Depends, HTTPException
from suspensionlab.backend.security.auth import UserContext, verify_api_key

logger = logging.getLogger(__name__)

# ── Bounded compute pool (#25) ────────────────────────────────────────────────

MAX_COMPUTE_WORKERS = max(2, min(8, os.cpu_count() or 4))
_compute_pool = ThreadPoolExecutor(
    max_workers=MAX_COMPUTE_WORKERS,
    thread_name_prefix="sl-compute",
)


async def bounded_run(fn: Callable[..., Any], *args: Any, timeout: float | None = None,
                      model: str | None = None) -> Any:
    """
    Run a blocking callable on the fixed-size compute pool with an optional timeout.

    Guarantees:
      * At most MAX_COMPUTE_WORKERS simulations execute simultaneously process-wide.
      * On timeout the caller gets TimeoutError immediately; the underlying job
        keeps its single worker slot until it exits (it can never spawn siblings).

    (#28) Records solver outcomes to Prometheus physics observability when a
    model name is supplied.
    """
    from suspensionlab.backend.observability import (
        record_solver_outcome, SIMULATION_CANCELLATIONS_TOTAL,
    )
    from suspensionlab.physics.exceptions import MathConvergenceError, PhysicsValidationError

    # SL-LSODA: a non-reentrant solver (LSODA) cannot run twice at once — the
    # second solve returns NaN instead of raising. Solve families that use one
    # take the process-wide solver lock; everything else is unchanged.
    from suspensionlab.backend.core.solver_lock import is_serialized, run_locked

    loop = asyncio.get_running_loop()
    if is_serialized(model):
        future = loop.run_in_executor(_compute_pool, run_locked, fn, *args)
    else:
        future = loop.run_in_executor(_compute_pool, fn, *args)
    try:
        if timeout is not None:
            result = await asyncio.wait_for(future, timeout=timeout)
        else:
            result = await future
    except asyncio.TimeoutError:
        if model:
            try:
                SIMULATION_CANCELLATIONS_TOTAL.labels(model=model).inc()
                record_solver_outcome(model, "cancelled")
            except Exception:
                pass
        raise
    except MathConvergenceError:
        if model:
            try:
                record_solver_outcome(model, "convergence_failed")
            except Exception:
                pass
        raise
    except PhysicsValidationError:
        if model:
            try:
                record_solver_outcome(model, "validation_failed")
            except Exception:
                pass
        raise
    except Exception:
        if model:
            try:
                record_solver_outcome(model, "error")
            except Exception:
                pass
        raise

    if model:
        try:
            record_solver_outcome(model, "converged")
        except Exception:
            pass
    return result


# ── Per-plan concurrency caps (#26) ───────────────────────────────────────────

PLAN_CONCURRENCY = {
    "FREE": 1,
    "PRO": 4,
    "ENTERPRISE": 16,
}

# ── Monthly simulation quota / metered overage (Tier A4) ─────────────────────
# "PRO includes 500 sims/mo" — every inline simulation request increments a
# monthly counter; exceeding the quota returns 402 with an upgrade CTA.
# The counter is the billing-grade metering record (Redis, TTL'd past month
# end so partial-month usage survives).

SIM_QUOTAS = {
    "FREE": 50,
    "PRO": 500,
    "ENTERPRISE": 5000,
}
MONTHLY_USAGE_TTL_S = 60 * 60 * 24 * 40  # 40 days — survives month boundary


def _month_key() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m")


def monthly_usage_key(user_id: str) -> str:
    return f"sim_usage:{user_id}:{_month_key()}"


async def get_monthly_usage(user_id: str, db=None) -> int:
    """
    Current-month simulation count for a user. Redis first; when Redis is
    unavailable falls back to the durable usage_counters table (Pass B) so the
    meter reflects actual runs instead of sticking at 0/500.
    """
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        redis_conn = get_async_redis_conn()
        if redis_conn is not None:
            value = await redis_conn.get(monthly_usage_key(user_id))
            return int(value or 0)
    except Exception:
        logger.warning("get_monthly_usage: Redis read failed for user %s", user_id)
    return await _get_monthly_usage_db(user_id, db)


async def _get_monthly_usage_db(user_id: str, db=None) -> int:
    """Durable monthly usage read from usage_counters."""
    import uuid as _uuid
    from sqlalchemy import select
    from suspensionlab.backend.database.models.usage_counter import UsageCounter

    owns_session = db is None
    if owns_session:
        from suspensionlab.backend.database.core import SessionLocal
        db = SessionLocal()
    try:
        result = await db.execute(
            select(UsageCounter.count).where(
                UsageCounter.user_id == _uuid.UUID(str(user_id)),
                UsageCounter.month == _month_key(),
            )
        )
        val = result.scalar_one_or_none()
        return int(val or 0)
    except Exception:
        logger.warning("get_monthly_usage: DB fallback failed for user %s", user_id)
        return 0
    finally:
        if owns_session:
            await db.close()


async def record_monthly_usage_db(db, user_id: str) -> int:
    """
    Increment the durable monthly counter for a user. Returns the new count.
    Caller owns the transaction (this function commits, since metering must
    survive even when the request's own work later fails).
    """
    import uuid as _uuid
    from sqlalchemy import select
    from suspensionlab.backend.database.models.usage_counter import UsageCounter

    uid = _uuid.UUID(str(user_id))
    month = _month_key()
    result = await db.execute(
        select(UsageCounter).where(
            UsageCounter.user_id == uid,
            UsageCounter.month == month,
        ).with_for_update()
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = UsageCounter(user_id=uid, month=month, count=0)
        db.add(row)
        try:
            await db.flush()
        except Exception:
            # Concurrent first insert — re-read the winner's row.
            await db.rollback()
            result = await db.execute(
                select(UsageCounter).where(
                    UsageCounter.user_id == uid,
                    UsageCounter.month == month,
                ).with_for_update()
            )
            row = result.scalar_one_or_none()
    row.count = int(row.count or 0) + 1
    await db.commit()
    return int(row.count)


async def meter_simulation(db, user_id: str, plan: str) -> int:
    """
    Record one simulation run against the user's monthly quota and enforce it.
    Redis primary, DB fallback when Redis is down (Pass B). Returns the usage
    count after recording. Raises HTTP 402 when the quota is exceeded.
    """
    from fastapi import HTTPException

    used: int | None = None
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        redis_conn = get_async_redis_conn()
    except Exception:
        redis_conn = None

    if redis_conn is not None:
        try:
            usage_key = monthly_usage_key(user_id)
            used = int(await redis_conn.incr(usage_key))
            await redis_conn.expire(usage_key, MONTHLY_USAGE_TTL_S)
        except Exception:
            logger.warning("meter_simulation: Redis incr failed for %s, using DB fallback", user_id)
            used = None

    if used is None:
        used = await record_monthly_usage_db(db, user_id)

    quota = SIM_QUOTAS.get(str(plan), SIM_QUOTAS["FREE"])
    if used > quota:
        raise HTTPException(
            status_code=402,
            detail=(
                f"Monthly simulation quota reached ({quota}/{quota} on the {plan} plan "
                f"for {_month_key()}). Upgrade your plan or buy simulation credits to continue."
            ),
        )
    return used


async def assert_user_concurrency(db, user_id: str, plan: str) -> None:
    """
    Reject new jobs when the user already has too many PENDING/RUNNING jobs.
    Raises HTTPException(429) — mapped by the exception handlers.
    """
    import uuid as _uuid
    from sqlalchemy import select, func
    from fastapi import HTTPException
    from suspensionlab.backend.database.models.job import JobRecord

    limit = PLAN_CONCURRENCY.get(plan, PLAN_CONCURRENCY["FREE"])
    active_states = ("PENDING", "RUNNING")

    result = await db.execute(
        select(func.count())
        .select_from(JobRecord)
        .where(
            JobRecord.user_id == _uuid.UUID(user_id),
            JobRecord.status.in_(active_states),
            JobRecord.deleted_at.is_(None),
        )
    )
    active = int(result.scalar_one())

    if active >= limit:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Concurrency limit reached: your {plan} plan allows {limit} concurrent "
                f"job(s) and you have {active} running. Wait for jobs to finish or upgrade."
            ),
        )


# ── Inline-compute guard (round-2 hostile audit fix #2) ──────────────────────
#
# Inline simulation endpoints (AI engineer, model validity, kinematics,
# durability, analytics) execute in-request instead of going through the job
# orchestrator, so `assert_user_concurrency` never sees them. This dependency
# caps concurrently-executing inline simulations per user via a Redis counter
# with the same per-plan limits. Fail-open when Redis is unavailable (matches
# the codebase-wide DEV behaviour), fail-closed on limit breach.

import inspect

async def _maybe_await(val, default=1):
    if inspect.isawaitable(val):
        return await val
    if isinstance(val, (int, float)):
        return val
    return default

INLINE_COUNTER_TTL_S = 300  # safety expiry so crashed requests cannot leak slots


async def inline_compute_guard(
    user: UserContext = Depends(verify_api_key),
) -> AsyncGenerator[UserContext, None]:
    """Lightweight concurrency guard for synchronous inline simulation endpoints.

    Incr / Decr a Redis counter per-user to enforce PLAN_CONCURRENCY caps.
    Enforces monthly quota limits per tier with 402 Payment Required response.
    """
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        redis_conn = get_async_redis_conn()
    except Exception:
        redis_conn = None

    if redis_conn is None:
        logger.warning("inline_compute_guard: Redis unavailable — inline concurrency cap not enforced.")
        # Pass B: metering must NOT silently skip when Redis is down — record
        # and enforce the monthly quota via the durable DB fallback.
        from suspensionlab.backend.database.core import SessionLocal
        try:
            async with SessionLocal() as meter_db:
                await meter_simulation(meter_db, user.user_id, str(user.plan))
        except HTTPException:
            raise
        except Exception:
            logger.warning("inline_compute_guard: DB metering fallback failed for user %s.", user.user_id)
        yield user
        return

    key = f"inline_conc:{user.user_id}"
    limit = PLAN_CONCURRENCY.get(str(user.plan), PLAN_CONCURRENCY["FREE"])
    try:
        current = await _maybe_await(redis_conn.incr(key), default=1)
        await _maybe_await(redis_conn.expire(key, INLINE_COUNTER_TTL_S))
    except Exception:
        current = 1

    if isinstance(current, (int, float)) and current > limit:
        try:
            await _maybe_await(redis_conn.decr(key))
        except Exception:
            pass
        raise HTTPException(
            status_code=429,
            detail=(
                f"Concurrency limit reached: your {user.plan} plan allows {limit} concurrent "
                f"simulation(s). Wait for the current one to finish or upgrade."
            ),
        )

    # ── Monthly quota metering (Tier A4) ─────────────────────────────────
    usage_key = monthly_usage_key(user.user_id)
    try:
        used = await _maybe_await(redis_conn.incr(usage_key), default=1)
        await _maybe_await(redis_conn.expire(usage_key, MONTHLY_USAGE_TTL_S))
    except Exception:
        used = 1

    quota = SIM_QUOTAS.get(str(user.plan), SIM_QUOTAS["FREE"])
    if isinstance(used, (int, float)) and used > quota:
        try:
            await _maybe_await(redis_conn.decr(usage_key))
            await _maybe_await(redis_conn.decr(key))
        except Exception:
            pass
        raise HTTPException(
            status_code=402,
            detail=(
                f"Monthly simulation quota reached ({quota}/{quota} on the {user.plan} plan "
                f"for {_month_key()}). Upgrade your plan or buy simulation credits to continue."
            ),
        )

    try:
        yield user
    finally:
        try:
            await _maybe_await(redis_conn.decr(key))
        except Exception:
            logger.warning("inline_compute_guard: failed to release slot for user %s.", user.user_id)
