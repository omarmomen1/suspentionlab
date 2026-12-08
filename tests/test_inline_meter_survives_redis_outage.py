"""The inline monthly meter when Redis is configured but unreachable.

`inline_compute_guard` has two paths. With no Redis client it takes a durable lease and
calls `_meter_inline_solve`, which writes the monthly counter to the database. With a Redis
client it increments a Redis key and never touches the database - and when that increment
throws, the exception is swallowed, `used` is set to 1, and the run is metered nowhere.

That is the state a deployment reaches when REDIS_URL is set and Redis is down: every
inline solve runs, nothing is counted, and no quota is ever reached. `_meter_inline_solve`
says metering must not be skipped just because Redis is down; these tests hold the guard to
it, and they fail against a guard that treats a failed increment as a successful count.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core import compute_governance as guard_module
from suspensionlab.backend.core import redis_client
from suspensionlab.backend.database import core as database_core
from suspensionlab.backend.database.models.usage_counter import UsageCounter


class _UnreachableRedis:
    """A client object that exists, as `aioredis.from_url` returns for a dead URL."""

    async def incr(self, *_args, **_kwargs):
        raise ConnectionError("Error 111 connecting to redis:6379. Connection refused.")

    async def decr(self, *_args, **_kwargs):
        raise ConnectionError("Error 111 connecting to redis:6379. Connection refused.")

    async def expire(self, *_args, **_kwargs):
        raise ConnectionError("Error 111 connecting to redis:6379. Connection refused.")


@pytest.fixture
async def counter_sessions(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(UsageCounter.__table__.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(database_core, "SessionLocal", maker)
    try:
        yield maker
    finally:
        await engine.dispose()


def _request():
    from types import SimpleNamespace

    return SimpleNamespace(url=SimpleNamespace(path="/api/v1/telemetry/correlation-cockpit"))


async def test_a_solve_is_metered_in_the_database_when_redis_is_unreachable(
    counter_sessions, monkeypatch
):
    """REDIS_URL set, Redis down, one gated solve: the durable counter must still move."""
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: _UnreachableRedis())

    from types import SimpleNamespace

    user = SimpleNamespace(user_id=str(uuid.uuid4()), plan="PRO")

    gen = guard_module.inline_compute_guard(request=_request(), user=user)
    await gen.__anext__()
    try:
        await gen.__anext__()
    except StopAsyncIteration:
        pass

    async with counter_sessions() as session:
        row = (
            await session.execute(
                select(UsageCounter).where(UsageCounter.user_id == uuid.UUID(user.user_id))
            )
        ).scalar_one_or_none()

    assert row is not None, (
        "the run was metered nowhere: Redis was down and the durable counter was never written"
    )
    assert row.count == 1


async def test_the_quota_still_bites_when_redis_is_unreachable(counter_sessions, monkeypatch):
    """A FREE plan that has spent its month is refused, even with Redis configured."""
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: _UnreachableRedis())

    from types import SimpleNamespace

    user = SimpleNamespace(user_id=str(uuid.uuid4()), plan="FREE")
    quota = guard_module.SIM_QUOTAS["FREE"]

    async with counter_sessions() as session:
        session.add(
            UsageCounter(
                user_id=uuid.UUID(user.user_id),
                month=guard_module._month_key(),
                count=quota,
            )
        )
        await session.commit()

    gen = guard_module.inline_compute_guard(request=_request(), user=user)
    with pytest.raises(Exception) as raised:
        await gen.__anext__()
    assert getattr(raised.value, "status_code", None) == 402
