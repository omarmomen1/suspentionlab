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
   A job whose heartbeat has gone stale is a dead process, not a running job:
   see `reap_stale_jobs()` and STALE_JOB_SECONDS below.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, AsyncGenerator, Callable, Optional

from fastapi import Depends, HTTPException, Request
from suspensionlab.backend.security.auth import UserContext, verify_api_key

logger = logging.getLogger(__name__)

# ── Bounded compute pool (#25) ────────────────────────────────────────────────

def _pool_size() -> int:
    """How many solver threads this deployment runs at once.

    Deliberately 1 by default, not ``max(2, min(8, cpu_count))``. Every inline
    solver route used to call its solver directly in the async handler, so on a
    single uvicorn worker the deployment already ran exactly one solve at a time -
    it just did it with the event loop blocked, so /auth/me took as long as the
    solve. Moving the solve onto a pool keeps that same concurrency and frees the
    loop; raising the worker count is a separate decision that needs a measured
    memory ceiling per solve, because two concurrent solves on a 512 MB instance
    can take the process down, which is worse than the freeze it replaces.

    SL_COMPUTE_WORKERS overrides it, clamped to 1..8.
    """
    raw = (os.getenv("SL_COMPUTE_WORKERS") or "").strip()
    try:
        workers = int(raw) if raw else 1
    except ValueError:
        workers = 1
    return max(1, min(8, workers))


MAX_COMPUTE_WORKERS = _pool_size()
_compute_pool = ThreadPoolExecutor(
    max_workers=MAX_COMPUTE_WORKERS,
    thread_name_prefix="sl-compute",
)

#: Set while a callable is running on a compute-pool thread. With a pool of one,
#: a pool callable that reaches another ``bounded_run`` would wait for a worker
#: that only it can free: a deadlock, not a queue. The nested call runs inline
#: instead, because the outer call already owns the slot.
_pool_thread = threading.local()


def _on_pool_thread() -> bool:
    return bool(getattr(_pool_thread, "active", False))


def _run_marked(fn: Callable[..., Any], *args: Any) -> Any:
    """Run ``fn`` on a pool thread with the nesting flag set."""
    _pool_thread.active = True
    try:
        return fn(*args)
    finally:
        _pool_thread.active = False


async def bounded_run(fn: Callable[..., Any], *args: Any, timeout: float | None = None,
                      model: str | None = None, **kwargs: Any) -> Any:
    """
    Run a blocking callable on the fixed-size compute pool with an optional timeout.

    Guarantees:
      * At most MAX_COMPUTE_WORKERS simulations execute simultaneously process-wide.
      * On timeout the caller gets TimeoutError immediately; the underlying job
        keeps its single worker slot until it exits (it can never spawn siblings).

    (#28) Records solver outcomes to Prometheus physics observability when a
    model name is supplied.

    Extra keyword arguments are forwarded to ``fn``. A caller that needs to pass one - a unit
    map, a flag - hands the solver itself and the keywords here, rather than wrapping it in a
    ``functools.partial`` first: the route-coverage guard follows the callable argument of this
    wrapper, and a partial hides the solver's name from it.
    """
    from suspensionlab.backend.observability import (
        record_solver_outcome, SIMULATION_CANCELLATIONS_TOTAL,
    )
    from suspensionlab.physics.exceptions import MathConvergenceError, PhysicsValidationError

    # SL-LSODA: a non-reentrant solver (LSODA) cannot run twice at once — the
    # second solve returns NaN instead of raising. Solve families that use one
    # take the process-wide solver lock; everything else is unchanged.
    from suspensionlab.backend.core.solver_lock import is_serialized, run_locked

    if _on_pool_thread():
        # Already inside the pool: run inline rather than queue behind ourselves.
        return fn(*args, **kwargs)

    loop = asyncio.get_running_loop()
    if kwargs:
        target: Callable[..., Any] = functools.partial(fn, *args, **kwargs)
        args_for_pool: tuple = ()
    else:
        target = fn
        args_for_pool = args
    if is_serialized(model):
        future = loop.run_in_executor(_compute_pool, _run_marked, run_locked, target, *args_for_pool)
    else:
        future = loop.run_in_executor(_compute_pool, _run_marked, target, *args_for_pool)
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

# ── Stale jobs: a dead process must not hold a slot ───────────────────────────
#
# A job row is written RUNNING by the process that runs it, and only that process
# writes the terminal status. When the process is killed mid-job — the 512 MB
# instance OOM-killed a default sweep on 2026-12-06 — the row stays RUNNING
# forever. It survived a full redeploy, because it lives in Postgres, not in the
# process, and it counted against the plan's concurrency cap for good: every
# solver page answered 429 "you have 1 running" with nothing running, on a fresh
# container. One crash locked the account out permanently.
#
# The age is taken from how long these jobs actually run, not a round number:
#   * the longest in-request job is a 14-DOF lap at 117-126 s (measured);
#   * the heartbeat writer stamps last_heartbeat every 5 s while the job runs;
#   * the in-request compute budget is 45-60 s (core/compute_timeout.py).
# 600 s is ~4.8x the longest observed job, so a healthy run is never reaped,
# and a killed one stops blocking within ten minutes of the crash.
STALE_JOB_SECONDS = int((os.getenv("SL_STALE_JOB_SECONDS") or "600").strip() or "600")

STALE_JOB_ERROR = (
    "Marked TIMEOUT: the process that owned this job stopped heartbeating "
    "(it was killed mid-job, most likely by the instance running out of memory), "
    "so the job is no longer counted as running."
)
STALE_CANCEL_ERROR = (
    "Marked CANCELLED: this job was waiting to be cancelled by a process that "
    "stopped heartbeating, so the cancellation will never be acted on."
)


def stale_job_cutoff(now=None):
    """Rows last heard from before this instant are treated as dead."""
    from datetime import datetime, timedelta, timezone

    return (now or datetime.now(timezone.utc)) - timedelta(seconds=STALE_JOB_SECONDS)


def _fresh_job_clause(cutoff):
    """SQL condition: the job was heard from at or after `cutoff`.

    coalesce, not `last_heartbeat IS NULL OR ...`: a row with no heartbeat stamp
    falls back to started_at, so an insert that never got a beat cannot look
    fresh forever.

    A row with NEITHER stamp counts as fresh. There is no evidence it is stale,
    and the two mistakes are not the same size: counting a dead row costs one
    429 the user can retry, while not counting a live row puts two solver jobs
    on one slot. This is not hypothetical — `started_at` and `last_heartbeat`
    are nullable with no server default in the schema (alembic/versions/
    7e44398ceef5_initial_schema.py), so a row inserted by anything other than
    the ORM has NULL in both, and `NULL >= cutoff` is NULL: the row vanished
    from the count. On Postgres (CI, Alembic-built schema) four seeded RUNNING
    jobs counted as zero and the 429 became a 202; on SQLite (`create_all`, with
    the model's server_default) the same rows got timestamps and counted.
    """
    from sqlalchemy import and_, func, or_
    from suspensionlab.backend.database.models.job import JobRecord

    stamped = func.coalesce(JobRecord.last_heartbeat, JobRecord.started_at)
    unstamped = and_(
        JobRecord.last_heartbeat.is_(None),
        JobRecord.started_at.is_(None),
    )
    return or_(stamped >= cutoff, unstamped)


async def reap_stale_jobs(db, user_id: str | None = None) -> int:
    """Mark rows left behind by a dead process as terminal. Returns rows touched.

    Covers both zombie states a killed process leaves:
      * PENDING/RUNNING with an expired heartbeat → TIMEOUT (frees the slot),
      * CANCEL_REQUESTED with an expired heartbeat → CANCELLED (the cancel
        signal it was waiting for will never be consumed by anything).
    """
    import uuid as _uuid
    from sqlalchemy import func, update
    from suspensionlab.backend.database.models.job import JobRecord

    cutoff = stale_job_cutoff()
    scope = [
        JobRecord.deleted_at.is_(None),
        func.coalesce(JobRecord.last_heartbeat, JobRecord.started_at) < cutoff,
    ]
    if user_id:
        scope.append(JobRecord.user_id == _uuid.UUID(str(user_id)))

    dead_run = await db.execute(
        update(JobRecord)
        .where(*scope, JobRecord.status.in_(("PENDING", "RUNNING")))
        .values(status="TIMEOUT", error=STALE_JOB_ERROR)
    )
    dead_cancel = await db.execute(
        update(JobRecord)
        .where(*scope, JobRecord.status == "CANCEL_REQUESTED")
        .values(status="CANCELLED", error=STALE_CANCEL_ERROR)
    )
    await db.commit()
    return int(dead_run.rowcount or 0) + int(dead_cancel.rowcount or 0)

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


def simulation_quota_for_plan(plan: str) -> int:
    """The monthly simulation ceiling for a plan.

    A plan with no entry of its own borrows the FREE ceiling. TRIAL is one of those: it has an
    evaluation budget of its own (50 runs across the 7 days, enforced by ``TrialService``) and no
    monthly entry, so its monthly ceiling is FREE's 50. The borrowing is named here rather than
    left incidental, because a plan that silently takes another plan's number is how a page ends
    up advertising an allowance the gate will not honour.
    """
    return SIM_QUOTAS.get(str(plan), SIM_QUOTAS["FREE"])


async def binding_allowance_for(db, user, trial) -> dict:
    """The allowance a principal may actually spend, for every payload that states one.

    Three payloads carry a trial account's numbers and all three reach the screen: /trials/status,
    the `trial` block of /trials/workspace, and /usage (the meter in the account menu). Each of them
    used to state one counter and leave the other out, and each was measured saying a number the
    solver then refused: /evaluation offered "10 / 50" while the gate answered 402 at 50/50, and
    /usage said "Trial runs used 40/50" with the same ten showing as available. This function is the
    one place that decides which cap governs, so a payload cannot pick a different rule from the
    gate.
    """
    used = await get_monthly_usage(str(getattr(user, "user_id", "")), db)
    # The trial arrives as the ORM row from every route, but a caller that hands over its
    # serialized form must not read as an empty budget: fall back to to_dict() rather than
    # silently reporting zero runs used and zero allowed.
    snapshot = trial.to_dict() if callable(getattr(trial, "to_dict", None)) else {}
    trial_count = getattr(trial, "simulation_run_count", None)
    trial_limit = getattr(trial, "simulation_run_limit", None)
    return allowance_summary(
        trial_count=int(trial_count if trial_count is not None else snapshot.get("simulation_run_count") or 0),
        trial_limit=int(trial_limit if trial_limit is not None else snapshot.get("simulation_run_limit") or 0),
        monthly_used=used,
        monthly_limit=simulation_quota_for_plan(str(getattr(user, "plan", ""))),
    )


def allowance_summary(
    *,
    trial_count: int,
    trial_limit: int,
    monthly_used: Optional[int],
    monthly_limit: int,
) -> dict:
    """Which allowance refuses this account first, and how much is left under it.

    A trial account carries two caps that both apply and are counted separately: the evaluation
    budget (runs across the 7 days) and the plan's monthly meter. They drift - the monthly meter
    resets on the 1st while the evaluation budget does not, and a route that debits the monthly
    meter without the evaluation budget pushes the other way - so a page that shows one of them can
    offer runs the gate refuses on the first press. This reports the smaller, names it, and carries
    both numbers so a reader can check the answer.

    A tie goes to the evaluation budget: it is the cap the evaluation page is about, and when the
    two are equal either one refuses the same run.

    An unreadable monthly meter is not an empty month: the summary reports the evaluation budget and
    leaves the monthly remaining unknown rather than claiming a number nobody can check.
    """
    trial_remaining = max(0, trial_limit - trial_count)
    if monthly_used is None:
        binding, remaining, limit = "trial", trial_remaining, trial_limit
        monthly_remaining: Optional[int] = None
    else:
        monthly_remaining = max(0, monthly_limit - monthly_used)
        if monthly_remaining < trial_remaining:
            binding, remaining, limit = "monthly", monthly_remaining, monthly_limit
        else:
            binding, remaining, limit = "trial", trial_remaining, trial_limit
    return {
        "binding": binding,
        "remaining": remaining,
        "limit": limit,
        "trial": {"used": trial_count, "limit": trial_limit, "remaining": trial_remaining},
        "monthly": {
            "used": monthly_used,
            "limit": monthly_limit,
            "remaining": monthly_remaining,
            "month": _month_key(),
        },
    }


async def get_monthly_usage(user_id: str, db=None) -> Optional[int]:
    """
    Current-month simulation count for a user. Redis first; when Redis is
    unavailable falls back to the durable usage_counters table (Pass B) so the
    meter reflects actual runs instead of sticking at 0/500.

    Returns None when the count cannot be read at all. None is not 0: a user at
    their limit whose counter is unreadable must not be shown an empty month.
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


async def _get_monthly_usage_db(user_id: str, db=None) -> Optional[int]:
    """Durable monthly usage read from usage_counters. None when the read fails.

    A missing row is a real zero (no runs this month). A failed read is not, and
    returning 0 for it tells the user their quota is untouched when nobody knows.
    """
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
        logger.warning("get_monthly_usage: DB read failed for user %s; usage is unknown", user_id, exc_info=True)
        return None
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


async def claim_monthly_usage_db(db, user_id: str, quota: int) -> tuple[int, bool]:
    """Take one run from the month's allowance, or report that it is spent.

    The check and the increment are one statement under the row lock, so two
    requests cannot both take the last run. A refusal leaves the count exactly
    where it was: the run did not happen, and an attempt that was refused must not
    push the reader further past a ceiling they have already hit. Returns
    ``(count, allowed)``, where ``count`` is the real counter either way.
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

    current = int(row.count or 0)
    if current >= quota:
        await db.rollback()  # nothing to write: the refusal must not move the count
        return current, False
    row.count = current + 1
    await db.commit()
    return current + 1, True


def _quota_detail(used: int, quota: int, plan: str) -> str:
    """The refusal sentence, carrying the count as it stands and the real cap.

    It printed the quota twice ("500/500") whatever the counter said, which is a
    number the reader cannot check against anything and, once the count ran past
    the cap, not even the count they had reached.
    """
    return (
        f"Monthly simulation quota reached ({used}/{quota} on the {plan} plan "
        f"for {_month_key()}). Upgrade your plan or buy simulation credits to continue."
    )


async def meter_simulation(db, user_id: str, plan: str) -> int:
    """
    Record one simulation run against the user's monthly quota and enforce it.
    Redis primary, DB fallback when Redis is down (Pass B). Returns the usage
    count after recording. Raises HTTP 402 when the quota is spent.

    A refused attempt does not spend a run: it is checked before the count moves,
    so pressing the button again cannot push the reader further past the cap. The
    sentence names the count as it stands and the cap, both real numbers.
    """
    from fastapi import HTTPException

    quota = simulation_quota_for_plan(str(plan))
    used: int | None = None
    usage_key = None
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

        if used is not None:
            if used > quota:
                # Put the attempt back: the run did not happen.
                try:
                    await redis_conn.decr(usage_key)
                except Exception:
                    logger.warning(
                        "meter_simulation: could not put back the counter for %s", user_id
                    )
                raise HTTPException(
                    status_code=402, detail=_quota_detail(used - 1, quota, plan)
                )
            return used

    used, allowed = await claim_monthly_usage_db(db, user_id, quota)
    if not allowed:
        raise HTTPException(status_code=402, detail=_quota_detail(used, quota, plan))
    return used


#: How long a synchronous route may hold a response open. The studio's rewrite hop gives up at
#: 30 s and answers 500 text/plain, so a bound at or above the hop is decoration: the route can
#: never reach it, and the client is cut with no answer. Twenty seconds leaves the hop room to
#: deliver, and a solve that cannot finish in it is refused honestly rather than cut silently.
#: The studio's rewrite hop gives up here and answers 500 text/plain. Named so the synchronous
#: bound can be compared against it rather than against a bare number.
PROXY_HOP_DEADLINE_S = 30.0

#: Measured on production, 12 Dec 2026, /simulate/full-car, through the studio proxy:
#:   profile step,    duration  5 s (default) ->  4.9 s
#:   profile step,    duration 12 s             ->  6.6 s
#:   profile step,    duration 60 s (schema max)-> 14.6 s
#:   profile iso8608, duration 30 s             -> 25.8 s, answered
#:   profile iso8608, duration 60 s             -> cut by the proxy at 31.2 s, 500 to the client
#: The last one is the defect this bound exists for. The bound is set from the hop, not from the
#: measured answer: 29 s is one second under the hop's own deadline, so the route answers before
#: the hop gives up and refuses only what the hop would have cut. An earlier draft used 26 s,
#: fitted to the 25.8 s measurement, and that was wrong in the same way this fix is about: every
#: solve finishing between 26 s and the hop's cut answers today and would have been refused, so a
#: bound drawn from the slowest observation would have turned working inputs into errors.
#:
#: Two caveats a future reader needs: the hop's cut was measured at 31.2 s on one deployment on
#: one afternoon against a configured 30 s, so a slower instance moves both numbers together; and
#: the durable fix is to make this route queued, which removes the bound. That becomes a release
#: blocker rather than a backlog item if the 60 s duration cap is ever widened, because that is
#: what would put ordinary inputs past the hop.
SYNC_SOLVE_DEADLINE_S = 29.0

#: What a synchronous route says when it runs out of that time. It names only what the product
#: can actually do: there is no queued /simulate/full-car route to send anyone to (the worker
#: knows SIMULATE_FULL, but no endpoint enqueues it), so the advice is the two knobs that move
#: the cost - a shorter duration, or a step profile instead of iso8608.
SYNC_SOLVE_TOO_HEAVY = (
    "This input is too heavy for a synchronous solve: it did not finish within "
    f"{SYNC_SOLVE_DEADLINE_S:.0f} seconds, so it was stopped rather than left to be cut by the "
    "proxy. Shorten the duration, or use a step profile rather than an ISO 8608 one. Nothing was "
    "charged for this attempt."
)


async def assert_simulation_quota(db, user_id: str, plan: str) -> None:
    """Refuse a run this account has no quota left for, without spending one.

    The check and the charge are separate calls because a synchronous route has to refuse
    before it starts work it may not be able to answer, and record the run only once it has an
    answer to hand back. A cut or failed solve must cost nothing.
    """
    from fastapi import HTTPException

    used = await get_monthly_usage(user_id, db)
    quota = simulation_quota_for_plan(str(plan))
    if used is not None and used >= quota:
        raise HTTPException(status_code=402, detail=_quota_detail(used, quota, str(plan)))


async def record_simulation_usage(db, user_id: str) -> None:
    """Record one run after its answer exists. Never raises.

    A meter that fails must not throw away an answer the user is about to receive, and it must
    not turn a delivered solve into an error page. The failure is logged for the operator.
    """
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn

        redis_conn = get_async_redis_conn()
        if redis_conn is not None:
            usage_key = monthly_usage_key(user_id)
            await redis_conn.incr(usage_key)
            await redis_conn.expire(usage_key, MONTHLY_USAGE_TTL_S)
            return
    except Exception:
        logger.warning("record_simulation_usage: Redis incr failed for %s, using DB", user_id)
    try:
        await record_monthly_usage_db(db, user_id)
    except Exception:
        logger.warning("record_simulation_usage: DB record failed for %s", user_id, exc_info=True)


async def assert_user_concurrency(db, user_id: str, plan: str) -> None:
    """
    Reject new jobs when the user already has too many PENDING/RUNNING jobs.
    Raises HTTPException(429) — mapped by the exception handlers.

    A job whose heartbeat has expired is a dead process, not a running job: it is
    reaped and it does not count. Without that, one OOM-killed job locks the
    account out of every solver page permanently.
    """
    import uuid as _uuid
    from sqlalchemy import select, func
    from fastapi import HTTPException
    from suspensionlab.backend.database.models.job import JobRecord

    limit = PLAN_CONCURRENCY.get(plan, PLAN_CONCURRENCY["FREE"])
    active_states = ("PENDING", "RUNNING")

    # Clean the record up so it stops showing as running, but never let the
    # cleanup be the reason a submission fails: the count below already ignores
    # stale rows on its own.
    try:
        await reap_stale_jobs(db, user_id=user_id)
    except Exception:
        logger.warning("reap_stale_jobs failed for user %s; counting only", user_id, exc_info=True)
        try:
            await db.rollback()
        except Exception:
            pass

    cutoff = stale_job_cutoff()
    result = await db.execute(
        select(func.count())
        .select_from(JobRecord)
        .where(
            JobRecord.user_id == _uuid.UUID(user_id),
            JobRecord.status.in_(active_states),
            JobRecord.deleted_at.is_(None),
            _fresh_job_clause(cutoff),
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


def _route_label(request: Request | None) -> str | None:
    """The path that took the lease, recorded so a stuck lease is diagnosable."""
    try:
        return request.url.path if request is not None else None
    except Exception:  # pragma: no cover - a URL that cannot be read is not a failure
        return None


async def _meter_inline_solve(user: UserContext) -> None:
    """Meter one monthly simulation through the durable counter.

    Raises 402 when the plan's monthly quota is spent. Metering must not be
    skipped just because Redis is down, which is why this is a DB write rather
    than a Redis increment.
    """
    from suspensionlab.backend.database.core import SessionLocal

    try:
        async with SessionLocal() as meter_db:
            await meter_simulation(meter_db, user.user_id, str(user.plan))
    except HTTPException:
        raise
    except Exception:
        # The solve is not blocked by a metering failure, but it is not silent either: an
        # unmetered run is a run the quota does not know about, and the log is the only place
        # that records it.
        logger.error(
            "inline_compute_guard: DB metering failed for user %s; this run was not counted",
            user.user_id,
            exc_info=True,
        )


async def simulation_quota_admission(
    request: Request,
    user: UserContext = Depends(verify_api_key),
) -> AsyncGenerator[UserContext, None]:
    """Refuse at the monthly cap before the body is parsed, and spend nothing doing it.

    The refusal and the charge are deliberately separate. `inline_compute_guard` increments the
    monthly counter before it yields, so a request that is then rejected - a 422 on a malformed
    body, a 500 from the solver - leaves the run spent with no answer to show for it. A user one
    run short of the cap who mistypes a payload loses that run.

    So this dependency only CHECKS (402, no counter movement) and holds the inline concurrency
    slot (429, released on every exit path). The handler calls `record_simulation_usage` once it
    has an answer, which is the same "a failed solve costs nothing" rule #572 established for
    the synchronous routes.

    Rejected means untouched. Accepted means charged.

    A principal whose id is not an account UUID is refused with 403 by the lease rather than
    raising inside it (`inline_leases.UnidentifiablePrincipal`): the request does not run, so the
    cap cannot be skipped for it, and the route answers a sentence instead of a stack trace.
    """
    from suspensionlab.backend.core.inline_leases import inline_lease

    plan = str(getattr(user, "plan", "FREE"))
    await assert_simulation_quota(None, str(user.user_id), plan)

    async with inline_lease(user=user, route=_route_label(request)):
        yield user


async def simulation_quota_admission_sync(
    request: Request,
    user: UserContext = Depends(verify_api_key),
) -> AsyncGenerator[UserContext, None]:
    """The same monthly cap, for handlers FastAPI runs in a threadpool.

    `simulation_quota_admission` leaves the charge to the handler, because an async handler can
    await `record_simulation_usage` once it has an answer. A `def` handler cannot: it runs in a
    worker thread with no event loop, so there is nothing for it to await. The charge therefore
    happens here, on the way out, and only when the handler returned rather than raised - a
    refusal, a 422 from the solver, or any other exception spends nothing, which is the same
    "a failed solve costs nothing" rule the async routes follow.

    The cap, the sentence and the counter are the ones the v1 solver routes use: 402 before the
    body is parsed, the plan and the month named in the message, one row in `usage_counters`.

    It does NOT take the inline concurrency lease. That cap is a separate decision for this
    surface: the ApexSim routes already carry a rate limit, and introducing a new 429 on an API
    that machine clients call is a change nobody asked for here.
    """
    from suspensionlab.backend.database.core import SessionLocal

    plan = str(getattr(user, "plan", "FREE"))
    await assert_simulation_quota(None, str(user.user_id), plan)

    completed = False
    try:
        yield user
        completed = True
    finally:
        if completed:
            try:
                async with SessionLocal() as meter_db:
                    await record_simulation_usage(meter_db, str(user.user_id))
            except Exception:  # pragma: no cover - metering must not fail the response
                logger.warning(
                    "simulation_quota_admission_sync: could not record the run for %s",
                    getattr(user, "user_id", None),
                    exc_info=True,
                )


async def inline_compute_guard(
    request: Request,
    user: UserContext = Depends(verify_api_key),
) -> AsyncGenerator[UserContext, None]:
    """Per-plan concurrency cap for inline simulation endpoints.

    Two enforcement paths, one cap (PLAN_CONCURRENCY):

    * Redis available - a per-user counter, decremented when the request ends;
    * Redis unavailable - a lease row in `inline_solve_leases`, heartbeated while
      the solve runs and reaped if the process holding it dies. See
      `core/inline_leases.py`.

    The second path is the one production runs: the deployed API reports
    `redis: disabled_in_process` on /ready. It used to log "inline concurrency cap
    not enforced" and let the request through, so no plan was capped at all on
    those routes.
    """
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        redis_conn = get_async_redis_conn()
    except Exception:
        redis_conn = None

    if redis_conn is None:
        from suspensionlab.backend.core.inline_leases import inline_lease

        async with inline_lease(user=user, route=_route_label(request)):
            await _meter_inline_solve(user)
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
    used: int | float | None
    try:
        used = await _maybe_await(redis_conn.incr(usage_key), default=1)
        await _maybe_await(redis_conn.expire(usage_key, MONTHLY_USAGE_TTL_S))
    except Exception:
        # Redis is configured but not answering. Treating that as "used = 1" counted the run
        # nowhere and let the quota never be reached, on every inline solver route, silently.
        # Fall back to the durable counter the lease path uses; it writes the month's row and
        # raises 402 itself when the plan is spent.
        logger.warning(
            "inline_compute_guard: Redis meter unavailable for user %s, "
            "falling back to the durable counter",
            user.user_id,
        )
        used = None
        await _meter_inline_solve(user)

    quota = simulation_quota_for_plan(str(user.plan))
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
