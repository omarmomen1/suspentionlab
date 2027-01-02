"""
backend/core/inline_leases.py
=============================
The durable half of the per-plan concurrency cap for inline solver requests.

`inline_compute_guard` enforced PLAN_CONCURRENCY with a Redis counter and failed
open when Redis was unavailable. Production runs with Redis disabled in process
(`redis: disabled_in_process` on /ready), so the counter never existed: the guard
logged "inline concurrency cap not enforced" and every inline solver route ran
uncapped on every plan. A TRIAL or FREE account could run any number of solver
requests at once, which is the opposite of what the plan says it buys.

This module is the enforcement that does not need Redis. It is the shape the job
registry already uses (`assert_user_concurrency` over `jobs`) and the one the
lap-run registry uses (`lapsim_runs.submit`):

  * acquire - one row is the lease; the count and the insert are a single
    ``INSERT ... SELECT ... WHERE (SELECT count(*) ...) < limit``, so taking a
    lease costs one round trip;
  * heartbeat - the holder rewrites `last_heartbeat` while it works, so a long
    solve is never mistaken for a dead one;
  * release - the row is deleted when the request ends, whether it succeeded,
    raised or was cancelled;
  * reap - a row whose heartbeat stopped is deleted rather than counted, and the
    reap runs only when an insert is refused, so a healthy deployment never pays
    for it and a stale lease still cannot lock an account out.

Timings are tuned to the longest inline solve rather than to a round number: the
sensitivity tornado is 13 quarter-car solves and measured 23.7 s in production,
and /sensitivity allows up to 180 s. A 15 s heartbeat with a 120 s stale window
means a live solve is refreshed eight times before it could ever be reaped.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Optional

from fastapi import HTTPException

from suspensionlab.backend.database.models.inline_solve_lease import InlineSolveLease

logger = logging.getLogger(__name__)


def _seconds_from_env(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


#: A lease whose heartbeat is older than this is treated as abandoned.
INLINE_LEASE_STALE_SECONDS = _seconds_from_env("SL_INLINE_LEASE_STALE_SECONDS", 120.0)
#: How often a holder refreshes its heartbeat.
INLINE_LEASE_HEARTBEAT_SECONDS = _seconds_from_env("SL_INLINE_LEASE_HEARTBEAT_SECONDS", 15.0)
#: No lease may outlive this, however recently it beat.
#:
#: The heartbeat proves liveness, not progress: a solve wedged in a loop keeps
#: beating and would hold its slot forever, which turns the cap into a permanent
#: lockout for that account. Nothing bounds a single solve's wall clock on the
#: lease-holding routes (only the lap-sim family wraps itself in a compute
#: budget), so the bound lives here.
#:
#: PROVISIONAL: 180 s is set from the slowest solve known today - the sensitivity
#: tornado, 13 quarter-car solves, measured at 23.7 s in production - with room
#: for a slower instance. Re-measure on the box before treating it as final.
INLINE_LEASE_MAX_AGE_SECONDS = _seconds_from_env("SL_INLINE_LEASE_MAX_AGE_SECONDS", 180.0)


def _session_factory():
    """A short-lived session for one lease operation.

    Leases never borrow the request's session: that session may be mid-transaction
    on the handler's behalf, and committing it to take a lease would commit work
    the handler has not finished.
    """
    from suspensionlab.backend.database.core import SessionLocal

    return SessionLocal()


class UnidentifiablePrincipal(ValueError):
    """The principal has no account UUID, so no lease can be keyed to it.

    Every lease row, and the monthly counter beside it, is keyed by the account
    UUID. A principal whose id is not one - an auth override in a test, a future
    provider with opaque ids - used to reach ``uuid.UUID()`` and raise a bare
    ValueError from inside the dependency, which answered 500 from the gate and
    never reached the route's own refusal.

    Subclasses ValueError so existing ``except ValueError`` handlers still catch it.
    """


#: What a request is told when its principal cannot be keyed to an account. It says what happened,
#: that nothing ran, and that nothing was charged - the same three facts every other refusal on a
#: solver route carries.
UNIDENTIFIABLE_PRINCIPAL_DETAIL = (
    "This request could not be matched to an account, so the run was not started and nothing "
    "was charged. If this keeps happening, contact support."
)


def _as_uuid(value: Any) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError) as exc:
        raise UnidentifiablePrincipal(f"{type(value).__name__} is not an account UUID") from exc


def _stale_cutoff(now: Optional[datetime] = None) -> datetime:
    return (now or datetime.now(timezone.utc)) - timedelta(seconds=INLINE_LEASE_STALE_SECONDS)


def _max_age_cutoff(now: Optional[datetime] = None) -> datetime:
    return (now or datetime.now(timezone.utc)) - timedelta(seconds=INLINE_LEASE_MAX_AGE_SECONDS)


def _fresh_clause(cutoff: datetime, max_age_cutoff: Optional[datetime] = None):
    """Rows heard from at or after `cutoff`.

    coalesce, not `last_heartbeat >= cutoff`: a row inserted by anything that did
    not stamp a heartbeat falls back to `started_at`, so it cannot look fresh
    forever. `NULL >= cutoff` is NULL, which would silently drop it from the
    count and let the cap under-count - the same trap `_fresh_job_clause` in
    compute_governance documents for the jobs table.
    """
    from sqlalchemy import and_, func, or_

    beating = or_(
        func.coalesce(InlineSolveLease.last_heartbeat, InlineSolveLease.started_at) >= cutoff,
        and_(
            InlineSolveLease.last_heartbeat.is_(None),
            InlineSolveLease.started_at.is_(None),
        ),
    )
    if max_age_cutoff is None:
        return beating
    # Fresh enough to be alive, and young enough to be worth waiting for.
    return and_(beating, InlineSolveLease.started_at >= max_age_cutoff)


def plan_limit(plan: Any) -> int:
    """The plan's cap. TRIAL and TEAM are not keys there, so they take the FREE
    floor, which is the behaviour PLAN_CONCURRENCY already had."""
    from suspensionlab.backend.core.compute_governance import PLAN_CONCURRENCY

    return int(PLAN_CONCURRENCY.get(str(plan), PLAN_CONCURRENCY["FREE"]))


def limit_message(plan: Any, limit: int, active: int | None = None) -> str:
    """What a refused solve says, in words that are true whoever is holding the lease.

    The holder is not necessarily the person reading this. A request whose response
    died at the proxy keeps its lease until it stops heartbeating, and the next
    attempt is refused while nothing is visible on the reader's screen, so the
    message says a run from an earlier request is still finishing rather than
    telling the reader they have one running. It names no duration, because how
    long the holder has left is not something this message can promise.

    `active` is the count when the caller knows it. When it does not - the last
    refusal in acquire_lease only knows the cap - the sentence states no count at
    all rather than repeating the limit as if it were the reader's own.
    """
    plural = "s" if limit != 1 else ""
    if active is None or active == 1:
        holder = "A run from an earlier request is still finishing"
    else:
        holder = f"{active} runs from earlier requests are still finishing"
    return (
        f"Concurrency limit reached: {holder}, so this one was not started. Wait for it "
        f"to finish and run this again. Your plan allows {limit} run{plural} at a time, "
        f"and upgrading raises that."
    )


async def reap_stale_leases(session, user_id: Any = None) -> int:
    """Delete leases whose holder stopped heartbeating. Returns rows removed."""
    from sqlalchemy import delete, select

    now = datetime.now(timezone.utc)
    stale_ids = select(InlineSolveLease.id).where(
        ~_fresh_clause(_stale_cutoff(now), _max_age_cutoff(now))
    )
    if user_id is not None:
        stale_ids = stale_ids.where(InlineSolveLease.user_id == _as_uuid(user_id))
    result = await session.execute(
        delete(InlineSolveLease).where(InlineSolveLease.id.in_(stale_ids))
    )
    await session.commit()
    return int(result.rowcount or 0)


async def active_lease_count(session, user_id: Any) -> int:
    """How many of this account's leases are still being heartbeated."""
    from sqlalchemy import func, select

    result = await session.execute(
        select(func.count())
        .select_from(InlineSolveLease)
        .where(
            InlineSolveLease.user_id == _as_uuid(user_id),
            _fresh_clause(_stale_cutoff(), _max_age_cutoff()),
        )
    )
    return int(result.scalar_one() or 0)


async def acquire_lease(
    *,
    user_id: Any,
    plan: Any,
    route: Optional[str] = None,
    limit: Optional[int] = None,
) -> uuid.UUID:
    """Take one lease for this account, or raise 429.

    One round trip on the happy path. When the insert is refused the stale rows
    are reaped and the insert is retried once, so a lease left behind by a killed
    process costs the next person one extra statement rather than a refusal.
    """
    from sqlalchemy import func, insert, literal, select

    cap = plan_limit(plan) if limit is None else int(limit)
    try:
        uid = _as_uuid(user_id)
    except UnidentifiablePrincipal:
        # Fail closed, and refuse rather than raise: a cap keyed to an account nobody can name is
        # not a cap, so this request does not run - but it is refused with a sentence the route can
        # return, not with a 500 from inside a dependency. The type is logged, never the value.
        #
        # 403 and not 503 or 401. The condition is permanent for this principal - the same id will
        # be unidentifiable on every retry - so it must not wear a status clients retry: 503 says
        # "come back later" and a client following that convention would loop against a solver
        # route, which is the thing the cap exists to prevent. 401 would blame the caller's
        # credential and send a client into a token refresh, when the credential may be perfectly
        # good and it is this server that cannot map it. 403 is the one answer that says no, now
        # and on every retry, without inviting either.
        logger.warning(
            "inline lease refused: principal has no account UUID (route=%s, plan=%s, id type=%s)",
            route,
            plan,
            type(user_id).__name__,
        )
        raise HTTPException(status_code=403, detail=UNIDENTIFIABLE_PRINCIPAL_DETAIL)
    lease_id = uuid.uuid4()

    async with _session_factory() as session:
        for attempt in (0, 1):
            now = datetime.now(timezone.utc)
            fresh = select(func.count()).select_from(InlineSolveLease).where(
                InlineSolveLease.user_id == uid,
                _fresh_clause(_stale_cutoff(now), _max_age_cutoff(now)),
            )
            stmt = insert(InlineSolveLease).from_select(
                ["id", "user_id", "plan", "route", "started_at", "last_heartbeat"],
                select(
                    literal(lease_id),
                    literal(uid),
                    literal(str(plan)),
                    literal(route),
                    literal(now),
                    literal(now),
                ).where(fresh.scalar_subquery() < cap),
            )
            result = await session.execute(stmt)
            await session.commit()
            if int(result.rowcount or 0) == 1:
                return lease_id

            if attempt == 0 and await reap_stale_leases(session, uid):
                continue

            active = await active_lease_count(session, uid)
            logger.info(
                "inline lease refused: user=%s plan=%s route=%s active=%s limit=%s",
                uid, plan, route, active, cap,
            )
            raise HTTPException(status_code=429, detail=limit_message(plan, cap, active))

    raise HTTPException(status_code=429, detail=limit_message(plan, cap))


async def release_lease(lease_id: uuid.UUID) -> None:
    """Give the lease back. Never raises: the request's result matters more."""
    from sqlalchemy import delete

    try:
        async with _session_factory() as session:
            await session.execute(delete(InlineSolveLease).where(InlineSolveLease.id == lease_id))
            await session.commit()
    except Exception:  # pragma: no cover - the stale reaper is the backstop
        logger.warning("inline lease %s could not be released", lease_id, exc_info=True)


async def release_lease_uninterrupted(lease_id: uuid.UUID, wait_seconds: float = 5.0) -> None:
    """Delete the row even when the request is being cancelled.

    A cancelled request used to skip the delete: ``CancelledError`` is not an
    ``Exception``, so it escaped ``release_lease``'s guard and the row survived
    until the stale reaper cleared it 120 s later. The account was then refused
    with "you have 1 running" for a solve nothing was running.

    The delete runs as its own task behind ``shield``, so a cancel delivered
    while it is in flight no longer kills it; the caller still sees the
    cancellation once the row is gone.
    """
    task = asyncio.ensure_future(release_lease(lease_id))
    deadline = asyncio.get_running_loop().time() + wait_seconds
    cancelled = False
    while not task.done():
        if asyncio.get_running_loop().time() > deadline:
            break
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled = True
            continue
    if cancelled:
        raise asyncio.CancelledError


async def _heartbeat_loop(lease_id: uuid.UUID, interval: Optional[float] = None) -> None:
    from sqlalchemy import update

    wait = INLINE_LEASE_HEARTBEAT_SECONDS if interval is None else float(interval)
    while True:
        await asyncio.sleep(wait)
        try:
            async with _session_factory() as session:
                await session.execute(
                    update(InlineSolveLease)
                    .where(InlineSolveLease.id == lease_id)
                    .values(last_heartbeat=datetime.now(timezone.utc))
                )
                await session.commit()
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - a missed beat is survivable
            logger.warning("inline lease %s heartbeat failed", lease_id, exc_info=True)


@asynccontextmanager
async def inline_lease(
    *,
    user: Any,
    route: Optional[str] = None,
    limit: Optional[int] = None,
) -> AsyncIterator[uuid.UUID]:
    """Hold one concurrency slot for the duration of the block."""
    user_id = getattr(user, "user_id", None) or getattr(user, "id", None)
    plan = getattr(user, "plan", "FREE") or "FREE"

    lease_id = await acquire_lease(user_id=user_id, plan=plan, route=route, limit=limit)
    beat = asyncio.create_task(_heartbeat_loop(lease_id))
    try:
        yield lease_id
    finally:
        beat.cancel()
        with contextlib.suppress(BaseException):
            await beat
        await release_lease_uninterrupted(lease_id)
