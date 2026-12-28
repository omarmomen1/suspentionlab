"""The ApexSim 2.0 compute endpoints spend the monthly simulation quota, and refuse at it.

ApexSim 2.0 was plan-gated PRO and nothing else: `/api/v2/apexsim/simulate`, `/compare` and
`/sensitivity` ran the lap engine with no monthly cap and no debit, so a PRO account at its limit
kept running there and the runs were never counted. Being gated to a plan is not the same thing as
being capped - the same distinction that let a TRIAL account keep solving on the quarter-car route.

The cap is declared on the compute sub-router rather than on each handler, so:
  * a route added to that surface later inherits it instead of having to remember it, and
  * the refusal resolves before the body is validated, which is why the at-cap tests post an EMPTY
    body and require 402. A check that ran inside the handler would answer 422 first.

The two endpoints that parse rather than solve - `/tire/parse` and `/telemetry/diagnose` - stay
outside the cap on purpose, and the last test pins that: at the cap an empty body there still
answers 422, which is what a route without the quota dependency does.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core.compute_governance import (
    SIM_QUOTAS,
    get_monthly_usage,
    simulation_quota_admission_sync,
)
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.security.auth import UserContext, verify_api_key

PLAN = "TRIAL"
# A TRIAL account is not a key in SIM_QUOTAS, so the guard takes the FREE allowance. TRIAL also sits
# at the PRO plan level, which is why it is admitted to this surface at all.
QUOTA = SIM_QUOTAS.get(PLAN, SIM_QUOTAS["FREE"])

_CAPPED = ["/api/v2/apexsim/simulate", "/api/v2/apexsim/compare", "/api/v2/apexsim/sensitivity"]
_NOT_CAPPED = ["/api/v2/apexsim/tire/parse", "/api/v2/apexsim/telemetry/diagnose"]


def _no_redis():
    from unittest.mock import patch

    return patch("suspensionlab.backend.core.redis_client.get_async_redis_conn", return_value=None)


@pytest.fixture
async def apexsim_app(monkeypatch):
    from suspensionlab.backend.api.main import app
    from suspensionlab.backend.database import core as db_core
    from suspensionlab.backend.database.core import get_db_dependency

    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(UsageCounter.__table__.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    # The dependency meters through its own session, because a `def` handler cannot await.
    monkeypatch.setattr(db_core, "SessionLocal", maker)

    user_id = uuid.uuid4()
    user = UserContext(
        user_id=str(user_id),
        plan=PLAN,
        email="apexsim-at-the-cap@suspensionlab.test",
        name="ApexSim At The Cap",
        onboarding_complete=True,
    )

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db
    app.dependency_overrides[verify_api_key] = lambda: user

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, maker, user

    app.dependency_overrides.pop(get_db_dependency, None)
    app.dependency_overrides.pop(verify_api_key, None)
    await engine.dispose()


async def _seed(maker, user_id, count: int) -> None:
    from suspensionlab.backend.core.compute_governance import _month_key

    async with maker() as session:
        session.add(UsageCounter(user_id=user_id, month=_month_key(), count=count))
        await session.commit()


async def _count(maker, user_id) -> int:
    async with maker() as session:
        with _no_redis():
            return await get_monthly_usage(str(user_id), db=session)


def _engine_must_not_be_built(*_args, **_kwargs):
    raise AssertionError("the lap engine was built for a request the cap should have refused")


@pytest.mark.asyncio
@pytest.mark.parametrize("path", _CAPPED)
async def test_each_compute_endpoint_refuses_at_the_cap_before_the_body_is_parsed(apexsim_app, monkeypatch, path):
    """402 on an EMPTY body is the ordering proof: validation would have answered 422 first."""
    client, maker, user = apexsim_app
    user_id = uuid.UUID(user.user_id)
    await _seed(maker, user_id, QUOTA)
    monkeypatch.setattr("suspensionlab.apexsim.router._build_engine", _engine_must_not_be_built)

    with _no_redis():
        response = await client.post(path, json={})

    assert response.status_code == 402, response.text
    detail = response.json()["detail"]
    # The same sentence the v1 solver routes use: the count, the cap, the plan and the month.
    assert f"({QUOTA}/{QUOTA} on the {PLAN} plan" in detail
    assert "Upgrade your plan or buy simulation credits" in detail
    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
@pytest.mark.parametrize("path", _CAPPED)
async def test_a_refused_call_does_not_spend_a_run(apexsim_app, monkeypatch, path):
    client, maker, user = apexsim_app
    user_id = uuid.UUID(user.user_id)
    await _seed(maker, user_id, QUOTA)
    monkeypatch.setattr("suspensionlab.apexsim.router._build_engine", _engine_must_not_be_built)

    with _no_redis():
        await client.post(path, json={})

    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
async def test_the_two_parsing_endpoints_are_outside_the_cap(apexsim_app):
    """At the cap they still reach validation, which is what a route without the quota does."""
    client, maker, user = apexsim_app
    user_id = uuid.UUID(user.user_id)
    await _seed(maker, user_id, QUOTA)

    with _no_redis():
        for path in _NOT_CAPPED:
            response = await client.post(path, json={})
            assert response.status_code == 422, (path, response.status_code, response.text)

    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
async def test_the_charge_lands_once_when_the_handler_returns(apexsim_app):
    """Debit on success, through the dependency's exit path - the part a `def` handler cannot do."""
    client, maker, user = apexsim_app
    user_id = uuid.UUID(user.user_id)
    await _seed(maker, user_id, QUOTA - 1)
    before = await _count(maker, user_id)

    generator = simulation_quota_admission_sync(request=None, user=user)
    with _no_redis():
        yielded = await generator.__anext__()
        assert yielded is user
        # A handler that returns resumes the dependency, which is what FastAPI does after the
        # response is sent: the generator runs to its end and stops.
        with pytest.raises(StopAsyncIteration):
            await generator.__anext__()
        after = await _count(maker, user_id)

    assert after == before + 1


@pytest.mark.asyncio
async def test_a_handler_that_raises_spends_nothing(apexsim_app):
    """A solver failure is not a run the customer got, so it is not charged."""
    client, maker, user = apexsim_app
    user_id = uuid.UUID(user.user_id)
    await _seed(maker, user_id, QUOTA - 1)
    before = await _count(maker, user_id)

    generator = simulation_quota_admission_sync(request=None, user=user)
    with _no_redis():
        await generator.__anext__()
        with pytest.raises(RuntimeError):
            await generator.athrow(RuntimeError("solver blew up"))
        after = await _count(maker, user_id)

    assert after == before
