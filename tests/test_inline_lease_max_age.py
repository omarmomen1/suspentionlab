"""
tests/test_inline_lease_max_age.py
==================================
The lease ceiling: no lease outlives `INLINE_LEASE_MAX_AGE_SECONDS`.

What was wrong: a lease was held for as long as its holder kept beating. The
heartbeat proves liveness, not progress, so a solve that wedged inside a loop
kept beating and kept its slot forever. On a FREE account that is one slot; with
a single compute pool it is every user blocked until a restart.

Three cases, and the last two exist so the ceiling cannot be confused with the
stale-heartbeat rule it sits beside:

  * a wedged-but-beating lease is not counted, is reaped, and does not block the
    account from being admitted;
  * with the ceiling disabled, that same row is counted and admitted - so the
    ceiling, not something else in the clause, is what does the rejecting;
  * a stale-heartbeat lease that is young enough to be inside the ceiling is
    still reaped by the heartbeat rule, so the two conditions are independent
    rather than one masking the other.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core import inline_leases
from suspensionlab.backend.database.models.inline_solve_lease import InlineSolveLease


@pytest.fixture
async def lease_sessions(monkeypatch):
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


def _user():
    from types import SimpleNamespace

    return SimpleNamespace(user_id=str(uuid.uuid4()), plan="FREE")


async def _wedged_but_beating(sessions, user):
    """Started long ago, still beating now: alive, and never going to finish."""
    now = datetime.now(timezone.utc)
    # Ten minutes: older than the 180 s ceiling, and the same row for both cases
    # whether or not the ceiling is patched out.
    started = now - timedelta(seconds=600)
    async with sessions() as session:
        session.add(
            InlineSolveLease(
                id=uuid.uuid4(),
                user_id=uuid.UUID(user.user_id),
                plan="FREE",
                route="/api/v1/sensitivity",
                started_at=started,
                last_heartbeat=now,
            )
        )
        await session.commit()


async def test_a_wedged_but_beating_lease_is_reaped_and_does_not_block(lease_sessions):
    user = _user()
    await _wedged_but_beating(lease_sessions, user)

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 0
        reaped = await inline_leases.reap_stale_leases(session, user.user_id)
        assert reaped, "the stale lease was not reaped"
        assert await inline_leases.active_lease_count(session, user.user_id) == 0

    async with inline_leases.inline_lease(user=user):
        async with lease_sessions() as session:
            assert await inline_leases.active_lease_count(session, user.user_id) == 1


async def test_with_the_ceiling_disabled_the_same_row_holds_the_slot(
    lease_sessions, monkeypatch
):
    """Negative control: the ceiling is what rejects, not the rest of the clause."""
    monkeypatch.setattr(inline_leases, "INLINE_LEASE_MAX_AGE_SECONDS", 10_000_000.0)
    user = _user()
    await _wedged_but_beating(lease_sessions, user)

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 1
        reaped = await inline_leases.reap_stale_leases(session, user.user_id)
        assert not reaped, "a lease inside its max age was reaped"

    with pytest.raises(HTTPException):
        async with inline_leases.inline_lease(user=user):
            pass


async def test_a_stale_heartbeat_inside_the_ceiling_is_still_reaped(lease_sessions):
    """The heartbeat rule still works on its own: the ceiling does not mask it."""
    user = _user()
    now = datetime.now(timezone.utc)
    stale = now - timedelta(seconds=inline_leases.INLINE_LEASE_STALE_SECONDS * 1.1)
    assert (now - stale).total_seconds() < inline_leases.INLINE_LEASE_MAX_AGE_SECONDS
    async with lease_sessions() as session:
        session.add(
            InlineSolveLease(
                id=uuid.uuid4(),
                user_id=uuid.UUID(user.user_id),
                plan="FREE",
                route="/api/v1/sensitivity",
                started_at=now - timedelta(seconds=1),
                last_heartbeat=stale,
            )
        )
        await session.commit()

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 0
        reaped = await inline_leases.reap_stale_leases(session, user.user_id)
        assert reaped, "the stale lease was not reaped"
