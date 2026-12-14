"""The half-car and full-car routes spend the evaluation budget, and refuse at either cap.

Measured on the deployed build 1919988b, 15 Dec 2026, against a TRIAL account
(suspensionlabstudio+film@gmail.com) through the API, reading both counters around each call:

    before          trial 7 of 50   monthly 7
    POST /api/v1/simulate/half-car   200   trial 7 of 50   monthly 8
    POST /api/v1/simulate/full-car   200   trial 7 of 50   monthly 9

So the monthly meter was working on both routes and the evaluation budget was not being spent at
all. `record_simulation_usage` was called and `TrialService.record_trial_usage` was not, and
`assert_trial_access` was never consulted, so a trial account could solve on these two pages at any
volume until the monthly cap happened to stop it - the 50-run evaluation had no ceiling here, and an
expired trial was never refused.

These tests assert the behaviour that was missing, not the shape of the call: one solve on each page
spends exactly one evaluation run, a trial already at its limit is refused, the monthly cap still
refuses, and a PAID account that still carries a CONVERTED trial row is not refused - the same
scoping the quarter-car route needs, because `assert_trial_access` refuses any account carrying a
trial row and a CONVERTED row reads as expired.

The solver itself is stubbed: these tests measure metering, not physics.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core.compute_governance import SIM_QUOTAS, _month_key
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.security.auth import UserContext, verify_api_key

# Every field on both schemas has a default, so an empty params/profile pair is a valid request.
_BODY = {"params": {}, "profile": {}}

_ROUTES = ["/api/v1/simulate/half-car", "/api/v1/simulate/full-car"]


def _stub_solver(monkeypatch) -> None:
    """Both pages run the same frozen physics behind a duration-aware HD wrapper.

    The wrapper is replaced with a plain answer: what is under test is whether the run is counted.
    """
    from suspensionlab.backend.api.routes.simulate import full_car as full_car_route
    from suspensionlab.backend.api.routes.simulate import half_car as half_car_route

    monkeypatch.setattr(half_car_route, "run_half_car_analysis_hd", lambda *_a, **_k: {"f_n_heave": 1.0})
    monkeypatch.setattr(
        full_car_route,
        "run_full_car_analysis_hd",
        lambda *_a, **_k: {"f_n_heave": 1.0, "metadata": {}},
    )


@pytest.fixture
async def solver_app(monkeypatch):
    """The real app, with the trial, job and usage tables on one test engine."""
    from suspensionlab.backend.api.main import app
    from suspensionlab.backend.database.core import get_db_dependency

    _stub_solver(monkeypatch)
    # No Redis: the monthly meter then takes its durable path, which the test can read back.
    # The suite's autouse fixture mocks a Redis whose reads always miss, which would make every
    # month look empty and hide the cap.
    monkeypatch.setattr("suspensionlab.backend.core.redis_client.get_async_redis_conn", lambda: None)
    monkeypatch.delenv("REDIS_URL", raising=False)

    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Trial.__table__.create)
        await conn.run_sync(JobRecord.__table__.create)
        await conn.run_sync(UsageCounter.__table__.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    def _use(plan: str, trial_status: str = "ACTIVE") -> UserContext:
        return UserContext(
            user_id=str(user_id),
            plan=plan,
            email=f"{plan.lower()}@suspensionlab.test",
            name=plan.title(),
            onboarding_complete=True,
            organization_id=str(org_id) if plan == "TRIAL" else None,
            is_trial=(plan == "TRIAL"),
            trial_status=trial_status,
        )

    async def _seed_trial(
        status: str = "ACTIVE", expires_in_days: int = 7, count: int = 0, limit: int = 50
    ) -> uuid.UUID:
        trial_id = uuid.uuid4()
        async with maker() as session:
            session.add(
                Trial(
                    id=trial_id,
                    organization_id=org_id,
                    user_id=user_id,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=expires_in_days),
                    status=status,
                    simulation_run_count=count,
                    simulation_run_limit=limit,
                )
            )
            await session.commit()
        return trial_id

    async def _seed_monthly(count: int) -> None:
        async with maker() as session:
            session.add(UsageCounter(user_id=user_id, month=_month_key(), count=count))
            await session.commit()

    async def _trial_count(trial_id: uuid.UUID) -> int:
        async with maker() as session:
            row = (await session.execute(select(Trial).where(Trial.id == trial_id))).scalar_one()
            return int(row.simulation_run_count)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, _use, _seed_trial, _seed_monthly, _trial_count, app

    app.dependency_overrides.pop(get_db_dependency, None)
    app.dependency_overrides.pop(verify_api_key, None)
    await engine.dispose()


def _as_user(app, user: UserContext) -> None:
    app.dependency_overrides[verify_api_key] = lambda: user


@pytest.mark.asyncio
@pytest.mark.parametrize("path", _ROUTES)
async def test_a_trial_solve_spends_exactly_one_evaluation_run(solver_app, path):
    """Before the fix this counter did not move on either page: the budget was never touched."""
    client, use, seed_trial, _seed_monthly, trial_count, app = solver_app
    trial_id = await seed_trial()
    before = await trial_count(trial_id)
    _as_user(app, use("TRIAL"))

    response = await client.post(path, json=_BODY)

    assert response.status_code == 200, response.text
    assert await trial_count(trial_id) == before + 1


@pytest.mark.asyncio
@pytest.mark.parametrize("path", _ROUTES)
async def test_a_trial_already_at_its_limit_is_refused(solver_app, path):
    """The evaluation ceiling had no effect on either page: 50 of 50 still solved, and for free."""
    client, use, seed_trial, _seed_monthly, trial_count, app = solver_app
    limit = 50
    trial_id = await seed_trial(count=limit, limit=limit)
    before = await trial_count(trial_id)
    _as_user(app, use("TRIAL"))

    response = await client.post(path, json=_BODY)

    assert response.status_code == 403, response.text
    assert await trial_count(trial_id) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("path", _ROUTES)
async def test_the_monthly_cap_still_refuses_and_spends_nothing(solver_app, path):
    """The gate that was already there stays there: a run at the monthly cap is refused, not charged."""
    client, use, seed_trial, seed_monthly, trial_count, app = solver_app
    trial_id = await seed_trial()
    before = await trial_count(trial_id)
    # The cap itself, not a number typed here: a TRIAL plan resolves to the FREE ceiling.
    await seed_monthly(SIM_QUOTAS["FREE"])
    _as_user(app, use("TRIAL"))

    response = await client.post(path, json=_BODY)

    assert response.status_code == 402, response.text
    assert await trial_count(trial_id) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("path", _ROUTES)
async def test_a_paid_account_with_a_leftover_trial_row_is_not_refused(solver_app, path):
    """The scoping that stops this fix from turning a paying customer away.

    `assert_trial_access` refuses any account that carries a trial row, and a CONVERTED row reads as
    expired. A PRO account that upgraded and kept its row must still solve, and must not be charged
    an evaluation run it no longer has.
    """
    client, use, seed_trial, _seed_monthly, trial_count, app = solver_app
    trial_id = await seed_trial(status="CONVERTED", expires_in_days=-30, count=50)
    before = await trial_count(trial_id)
    _as_user(app, use("PRO", trial_status="CONVERTED"))

    response = await client.post(path, json=_BODY)

    assert response.status_code == 200, response.text
    assert await trial_count(trial_id) == before
