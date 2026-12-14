"""The two correlation GETs that run a solver are admitted and metered like any other.

GET /telemetry/correlation-cockpit runs run_quarter_car_analysis through
TelemetryCorrelationService.get_correlation_cockpit, and GET /telemetry/channel-detail
runs the quarter-car and half-car solvers through get_channel_detail. Neither carried
solver_gate, so neither spent a run and neither refused at the cap.

The router's require_plan(PRO) is not that gate. It says which page shows the feature,
and TRIAL sits at the same privilege level as PRO, so an evaluation account could solve
here for free while the same account was refused on every other solver route.

These tests hold the shape rather than the number: at the cap the route refuses with 402
from the dependency, before the handler parses anything, and the solver is never reached;
one run below the cap the solve happens and the month's counter moves by exactly one.
"""
from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core import inline_leases
from suspensionlab.backend.core.compute_governance import SIM_QUOTAS, get_monthly_usage
from suspensionlab.backend.database.models.inline_solve_lease import InlineSolveLease
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.security.auth import UserContext, verify_api_key

PLAN = "TRIAL"
QUOTA = SIM_QUOTAS.get(PLAN, SIM_QUOTAS["FREE"])


def _no_redis():
    return patch("suspensionlab.backend.core.redis_client.get_async_redis_conn", return_value=None)


async def _app(monkeypatch, plan: str):
    PLAN = plan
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
        await conn.run_sync(InlineSolveLease.__table__.create)
        await conn.run_sync(Trial.__table__.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    monkeypatch.setattr(db_core, "SessionLocal", maker)
    monkeypatch.setattr(inline_leases, "_session_factory", lambda: maker())

    user = UserContext(
        user_id=str(uuid.uuid4()),
        plan=plan,
        email="correlation-cap@suspensionlab.test",
        name="Correlation Cap",
        onboarding_complete=True,
    )

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db
    app.dependency_overrides[verify_api_key] = lambda: user

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, maker, uuid.UUID(user.user_id)

    app.dependency_overrides.pop(get_db_dependency, None)
    app.dependency_overrides.pop(verify_api_key, None)
    await engine.dispose()


@pytest.fixture
async def capped_app(monkeypatch):
    async for ctx in _app(monkeypatch, "TRIAL"):
        yield ctx


@pytest.fixture
async def pro_app(monkeypatch):
    async for ctx in _app(monkeypatch, "PRO"):
        yield ctx


async def _seed(maker, user_id, count: int) -> None:
    from suspensionlab.backend.core.compute_governance import _month_key

    async with maker() as session:
        session.add(UsageCounter(user_id=user_id, month=_month_key(), count=count))
        await session.commit()


async def _count(maker, user_id) -> int:
    async with maker() as session:
        with _no_redis():
            return await get_monthly_usage(str(user_id), db=session)


def _solver_must_not_run(*_args, **_kwargs):
    raise AssertionError("the solver was invoked for a request the cap should have refused")


@pytest.mark.asyncio
async def test_cockpit_refuses_at_the_cap_and_never_solves(capped_app, monkeypatch):
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA)
    monkeypatch.setattr(
        "suspensionlab.backend.services.telemetry_correlation_service.TelemetryCorrelationService.get_correlation_cockpit",
        _solver_must_not_run,
    )

    with _no_redis():
        response = await client.get("/telemetry/correlation-cockpit")

    assert response.status_code == 402, response.text
    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
async def test_cockpit_below_the_cap_spends_exactly_one_run(pro_app):
    client, maker, user_id = pro_app
    quota = SIM_QUOTAS["PRO"]
    await _seed(maker, user_id, quota - 1)

    with _no_redis():
        response = await client.get("/telemetry/correlation-cockpit")

    assert response.status_code == 200, response.text
    assert await _count(maker, user_id) == quota


@pytest.mark.asyncio
async def test_channel_detail_refuses_at_the_cap_and_never_solves(capped_app, monkeypatch):
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA)
    monkeypatch.setattr(
        "suspensionlab.backend.services.telemetry_correlation_service.TelemetryCorrelationService.get_channel_detail",
        _solver_must_not_run,
    )

    with _no_redis():
        response = await client.get("/telemetry/channel-detail")

    assert response.status_code == 402, response.text
    assert await _count(maker, user_id) == QUOTA
