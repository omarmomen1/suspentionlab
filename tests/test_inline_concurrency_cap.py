"""
tests/test_inline_concurrency_cap.py
====================================
The inline concurrency cap, enforced without Redis.

What was wrong: `inline_compute_guard` capped concurrent inline solves with a
Redis counter and failed open when Redis was unavailable. Production runs with
Redis disabled in process (`redis: disabled_in_process` on /ready), so the
counter never existed, the guard logged "inline concurrency cap not enforced" and
every inline solver route ran uncapped on every plan - a TRIAL or FREE account
could run any number of solves at once.

These tests drive the durable half (`core/inline_leases.py`) against a real
database engine, and drive the guard itself with Redis stubbed out, so they fail
if the cap ever goes back to being a log line.
"""
from __future__ import annotations

import asyncio
import inspect
import uuid
from contextlib import AsyncExitStack
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core import inline_leases
from suspensionlab.backend.database.models.inline_solve_lease import InlineSolveLease


@pytest.fixture
async def lease_sessions(monkeypatch):
    """A real engine holding only the lease table, wired into the module."""
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(InlineSolveLease.__table__.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(inline_leases, "_session_factory", lambda: maker())
    try:
        yield maker
    finally:
        await engine.dispose()


def _user(plan: str = "FREE") -> SimpleNamespace:
    return SimpleNamespace(user_id=str(uuid.uuid4()), plan=plan)


async def test_free_plan_allows_one_inline_solve_at_a_time(lease_sessions):
    user = _user("FREE")

    async with inline_leases.inline_lease(user=user):
        with pytest.raises(HTTPException) as refused:
            async with inline_leases.inline_lease(user=user):
                pass

    assert refused.value.status_code == 429
    assert "the FREE plan allows 1 concurrent simulation" in refused.value.detail


async def test_pro_plan_allows_four_and_refuses_the_fifth(lease_sessions):
    user = _user("PRO")

    async with AsyncExitStack() as stack:
        for _ in range(4):
            await stack.enter_async_context(inline_leases.inline_lease(user=user))
        with pytest.raises(HTTPException) as refused:
            async with inline_leases.inline_lease(user=user):
                pass

    assert refused.value.status_code == 429
    assert "the PRO plan allows 4 concurrent simulations" in refused.value.detail


async def test_a_second_account_is_not_affected_by_the_first(lease_sessions):
    first, second = _user("FREE"), _user("FREE")

    async with inline_leases.inline_lease(user=first):
        async with inline_leases.inline_lease(user=second):
            pass


async def test_the_lease_is_released_when_the_solve_ends(lease_sessions):
    user = _user("FREE")

    async with inline_leases.inline_lease(user=user):
        pass
    # The slot is free again, so a second solve is admitted rather than refused.
    async with inline_leases.inline_lease(user=user):
        pass


async def test_the_lease_is_released_when_the_solve_raises(lease_sessions):
    user = _user("FREE")

    with pytest.raises(RuntimeError):
        async with inline_leases.inline_lease(user=user):
            raise RuntimeError("solver diverged")

    async with inline_leases.inline_lease(user=user):
        pass


async def test_an_orphaned_lease_does_not_block_the_account(lease_sessions):
    """A lease whose process died must not cost the person their slot."""
    user = _user("FREE")
    abandoned = datetime.now(timezone.utc) - timedelta(
        seconds=inline_leases.INLINE_LEASE_STALE_SECONDS * 3
    )

    async with lease_sessions() as session:
        session.add(
            InlineSolveLease(
                id=uuid.uuid4(),
                user_id=uuid.UUID(user.user_id),
                plan="FREE",
                route="/api/v1/sensitivity",
                started_at=abandoned,
                last_heartbeat=abandoned,
            )
        )
        await session.commit()

    async with inline_leases.inline_lease(user=user):
        pass

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 0
        assert await inline_leases.reap_stale_leases(session, user.user_id) == 1
        assert await inline_leases.active_lease_count(session, user.user_id) == 0


async def test_an_orphan_that_blocks_the_slot_is_reaped_then_admitted(
    lease_sessions, monkeypatch
):
    """The refusal path reaps and retries, so a dead lease costs one extra statement."""
    user = _user("FREE")
    abandoned = datetime.now(timezone.utc) - timedelta(
        seconds=inline_leases.INLINE_LEASE_STALE_SECONDS * 3
    )

    async with lease_sessions() as session:
        session.add(
            InlineSolveLease(
                id=uuid.uuid4(),
                user_id=uuid.UUID(user.user_id),
                plan="FREE",
                route="/api/v1/kinematics/optimize",
                started_at=abandoned,
                last_heartbeat=abandoned,
            )
        )
        await session.commit()

    # Count only fresh rows: the orphan does not count, so the slot is granted.
    async with inline_leases.inline_lease(user=user):
        async with lease_sessions() as session:
            assert await inline_leases.active_lease_count(session, user.user_id) == 1


async def test_a_heartbeat_keeps_a_long_solve_from_being_reaped(lease_sessions, monkeypatch):
    """A solve that outlives the stale window is still live, because it beats."""
    monkeypatch.setattr(inline_leases, "INLINE_LEASE_STALE_SECONDS", 0.4)
    monkeypatch.setattr(inline_leases, "INLINE_LEASE_HEARTBEAT_SECONDS", 0.05)
    user = _user("FREE")

    async with inline_leases.inline_lease(user=user):
        await asyncio.sleep(1.0)
        async with lease_sessions() as session:
            assert await inline_leases.active_lease_count(session, user.user_id) == 1
        with pytest.raises(HTTPException):
            async with inline_leases.inline_lease(user=user):
                pass


async def test_the_guard_enforces_the_cap_with_redis_disabled(lease_sessions, monkeypatch):
    """The deployed configuration: Redis absent, and the cap still holds."""
    from suspensionlab.backend.core import compute_governance as guard_module
    from suspensionlab.backend.core import redis_client
    from suspensionlab.backend.database import core as database_core

    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    monkeypatch.setattr(database_core, "SessionLocal", lease_sessions)

    async def _meter(*_args, **_kwargs):
        return 1

    monkeypatch.setattr(guard_module, "meter_simulation", _meter)

    user = SimpleNamespace(user_id=str(uuid.uuid4()), plan="FREE")
    request = SimpleNamespace(url=SimpleNamespace(path="/api/v1/sensitivity"))

    holding = guard_module.inline_compute_guard(request=request, user=user)
    await holding.__anext__()

    refused = guard_module.inline_compute_guard(request=request, user=user)
    with pytest.raises(HTTPException) as error:
        await refused.__anext__()
    assert error.value.status_code == 429

    with pytest.raises(StopAsyncIteration):
        await holding.__anext__()

    # Released with the first request: the next one is admitted.
    admitted = guard_module.inline_compute_guard(request=request, user=user)
    await admitted.__anext__()
    with pytest.raises(StopAsyncIteration):
        await admitted.__anext__()


async def test_the_heartbeat_keeps_beating_while_the_solve_runs_on_the_pool(lease_sessions, monkeypatch):
    """A solve on the compute pool must not starve its own lease's heartbeat.

    The heartbeat is an asyncio task on the event loop and the solve now runs on
    a pool thread. If the loop were blocked by the solve - which is what the
    route handlers did before the off-loop move - no beat could land while the
    solve was in flight, the row would age past the stale window, and the next
    request would reap the lease of a solve that is still running.

    The poller records beats that land *before* the solve returns, so a beat that
    only catches up afterwards does not count.
    """
    import time as _time

    from sqlalchemy import select

    from suspensionlab.backend.core.compute_governance import bounded_run

    monkeypatch.setattr(inline_leases, "INLINE_LEASE_HEARTBEAT_SECONDS", 0.05)
    user = _user("PRO")

    async def heartbeat_of(lease_id):
        async with lease_sessions() as session:
            result = await session.execute(
                select(InlineSolveLease.last_heartbeat).where(InlineSolveLease.id == lease_id)
            )
            return result.scalar_one()

    async with inline_leases.inline_lease(user=user) as lease_id:
        beats_during_solve: set = set()
        finished = False

        async def poll():
            while not finished:
                value = await heartbeat_of(lease_id)
                if not finished:
                    beats_during_solve.add(value)
                await asyncio.sleep(0.02)

        poller = asyncio.create_task(poll())
        await asyncio.sleep(0.02)
        await bounded_run(_time.sleep, 0.4)
        finished = True
        await poller

        # The lease is still the live one: the solve did not reap its own row.
        async with lease_sessions() as session:
            still_there = await session.execute(
                select(InlineSolveLease.id).where(InlineSolveLease.id == lease_id)
            )
        assert still_there.scalar_one_or_none() == lease_id, "the lease disappeared while its own solve ran"

    assert len(beats_during_solve) >= 3, (
        f"only {len(beats_during_solve)} heartbeat value(s) landed while the solve was in "
        f"flight: the loop is blocked by the solve and the lease would age out mid-solve"
    )


def test_the_guard_no_longer_claims_the_cap_is_unenforced():
    from suspensionlab.backend.core import compute_governance as guard_module

    source = inspect.getsource(guard_module)
    assert "inline concurrency cap not enforced." not in source
    assert "inline_lease" in source, "the Redis-down path must take a lease, not skip the cap"


def test_the_refusal_tells_the_person_what_to_do():
    message = inline_leases.limit_message("FREE", 1, 1)
    assert "the FREE plan allows 1 concurrent simulation" in message
    assert "A solve from an earlier request is still finishing" in message
    assert "this request was not started" in message
    assert "Trying again shortly will work" in message
    assert "upgrade your plan" in message


def test_the_refusal_does_not_accuse_the_person_or_promise_a_duration():
    """The holder is another request by definition; say so, and promise nothing.

    Production read "you have 1 running" while nothing was running on the
    customer's screen, and the lockout lasted about 90 s, which no message could
    have promised.
    """
    message = inline_leases.limit_message("TRIAL", 1, 1)
    assert "you have" not in message
    assert "90" not in message
    assert "seconds" not in message.lower()
    assert "1 run in flight" in message

    many = inline_leases.limit_message("PRO", 4, 4)
    assert "4 runs in flight" in many
    assert "you have" not in many
