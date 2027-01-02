"""
tests/test_inline_lease_release_on_cancel.py
============================================
A cancelled request must still give its concurrency slot back.

The production failure this covers: a 24 s tornado was dropped at the platform
proxy after 4.8 s. The request was cancelled, the row in `inline_solve_leases`
was never deleted, and for about 90 s every retry was refused with "you have 1
running" while nothing was running on the customer's screen.

`release_lease` catches `Exception`, and `CancelledError` is not an `Exception`,
so a cancel that lands while the delete is in flight escapes it and the row
survives until the stale reaper clears it 120 s after the last heartbeat.
"""
from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace

import pytest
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


def _user(plan: str = "PRO") -> SimpleNamespace:
    return SimpleNamespace(user_id=str(uuid.uuid4()), plan=plan)


async def test_a_cancelled_request_still_releases_its_lease(lease_sessions, monkeypatch):
    user = _user("PRO")
    original_release = inline_leases.release_lease

    async def slow_release(lease_id):
        # A delete slow enough for a second cancel to land inside it, which is
        # what a real cancellation during a database round trip looks like.
        await asyncio.sleep(0.2)
        await original_release(lease_id)

    monkeypatch.setattr(inline_leases, "release_lease", slow_release)

    entered = asyncio.Event()

    async def holder():
        async with inline_leases.inline_lease(user=user):
            entered.set()
            await asyncio.sleep(10)

    task = asyncio.create_task(holder())
    await entered.wait()

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 1

    task.cancel()              # the request is cancelled...
    await asyncio.sleep(0.05)  # ...the finally starts and enters the delete...
    task.cancel()              # ...and a second cancel lands inside it

    with pytest.raises(asyncio.CancelledError):
        await task

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 0, (
            "the lease survived a cancelled request: the account is locked out of a cap "
            "nothing is using until the stale reaper clears it"
        )


async def test_a_normal_release_is_unchanged(lease_sessions):
    user = _user("PRO")

    async with inline_leases.inline_lease(user=user):
        async with lease_sessions() as session:
            assert await inline_leases.active_lease_count(session, user.user_id) == 1

    async with lease_sessions() as session:
        assert await inline_leases.active_lease_count(session, user.user_id) == 0
