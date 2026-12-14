"""The quarter-car route spends the trial budget, and refuses an expired trial.

Measured on production, 14 Dec 2026, on a brand-new TRIAL account created through /auth/register:
two completed quarter-car solves, `GET /api/v1/trials/status` reporting `simulation_run_count` 0 of
50 before and after, and the account's `usage_counters` row at 6 for the month. So the monthly meter
was working and the evaluation budget was not being spent at all.

The cause was a principal passed as a plain dict where attributes are read.
`SimulationService.execute_or_enqueue` handed `TrialService.assert_trial_access` and
`record_trial_usage` a dict; both read `getattr(user, "user_id")`, `getattr(user, "organization_id")`
and `getattr(user, "plan")`, and on a dict all three come back None or empty. So
`get_trial_for_user(None, None)` took its "no ids, return None" branch, the "plan claims TRIAL but
the record is missing" refusal could not fire because the plan read as empty, and the whole block
was a no-op. Trial accounts solved without spending a run, and an expired trial was never refused on
this path - the route behind the quarter-car page, which is the first page a buyer lands on.

These tests assert the behaviour that was missing, not the shape of the call: a trial solve spends
exactly one evaluation run, an expired trial is refused, and a PAID account that still carries a
CONVERTED trial row is not refused. That last one is the regression the scoping exists to prevent:
`assert_trial_access` refuses any account carrying a trial row, and `Trial.is_expired()` is true for
a CONVERTED row, so enforcing it for everyone would refuse a paying customer for a trial they have
already left. The production database has exactly one such row (a PRO account whose trial reads
CONVERTED), which is why it is a test rather than a note.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.security.auth import UserContext, verify_api_key

# Every field on both schemas has a default, so an empty params/profile pair is a valid request.
_BODY = {"params": {}, "profile": {}}


@pytest.fixture
async def quarter_car(monkeypatch):
    """The real app, with the trial and job tables on one test engine."""
    from suspensionlab.backend.api.main import app
    from suspensionlab.backend.database.core import get_db_dependency
    from suspensionlab.backend.workers import unified_worker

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

    # The solve itself is not what these tests are about: the trial charge happens before the job
    # exists, and the job's own execution is stubbed so the test measures metering, not physics.
    async def _stub_run_job(**_kwargs):
        return {"status": "COMPLETED"}

    monkeypatch.setattr(unified_worker, "_run_job_async", _stub_run_job)
    # No Redis: the service then takes its in-process path instead of an enqueue.
    monkeypatch.delenv("REDIS_URL", raising=False)

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    def _use(plan: str, trial_status: str = "ACTIVE", expires_in_days: int = 7) -> UserContext:
        return UserContext(
            user_id=str(user_id),
            plan=plan,
            email=f"{plan.lower()}@suspensionlab.test",
            name=plan.title(),
            onboarding_complete=True,
            # Only the trial account is placed in an organisation: a paid account with an
            # organisation and no role derives no permissions, and this test is about the trial
            # scoping rather than about role derivation.
            organization_id=str(org_id) if plan == "TRIAL" else None,
            is_trial=(plan == "TRIAL"),
            trial_status=trial_status,
        )

    async def _seed_trial(status: str = "ACTIVE", expires_in_days: int = 7, count: int = 0) -> uuid.UUID:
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
                    simulation_run_limit=50,
                )
            )
            await session.commit()
        return trial_id

    async def _trial_count(trial_id: uuid.UUID) -> int:
        async with maker() as session:
            row = (await session.execute(select(Trial).where(Trial.id == trial_id))).scalar_one()
            return int(row.simulation_run_count)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, _use, _seed_trial, _trial_count, app

    app.dependency_overrides.pop(get_db_dependency, None)
    app.dependency_overrides.pop(verify_api_key, None)
    await engine.dispose()


def _as_user(app, user: UserContext) -> None:
    app.dependency_overrides[verify_api_key] = lambda: user


@pytest.mark.asyncio
async def test_a_trial_solve_spends_exactly_one_evaluation_run(quarter_car):
    """Before the fix this stayed at zero: the trial budget was never touched on this route."""
    client, use, seed_trial, trial_count, app = quarter_car
    trial_id = await seed_trial()
    before = await trial_count(trial_id)
    _as_user(app, use("TRIAL"))

    response = await client.post("/api/v1/simulate", json=_BODY)

    assert response.status_code == 200, response.text
    assert await trial_count(trial_id) == before + 1


@pytest.mark.asyncio
async def test_an_expired_trial_is_refused_on_the_quarter_car_route(quarter_car):
    """Before the fix this answered 200 and solved: the 7-day clock was not enforced here at all."""
    client, use, seed_trial, trial_count, app = quarter_car
    trial_id = await seed_trial(expires_in_days=-1)
    before = await trial_count(trial_id)
    _as_user(app, use("TRIAL", trial_status="EXPIRED"))

    response = await client.post("/api/v1/simulate", json=_BODY)

    assert response.status_code == 403, response.text
    body = response.text.lower()
    assert "evaluation" in body or "expired" in body
    assert await trial_count(trial_id) == before


@pytest.mark.asyncio
async def test_a_paid_account_with_a_leftover_trial_row_is_not_refused(quarter_car):
    """The scoping that stops this fix from turning a paying customer away.

    `assert_trial_access` refuses any account that carries a trial row, and a CONVERTED row reads as
    expired. A PRO account that upgraded and kept its row must still solve.
    """
    client, use, seed_trial, trial_count, app = quarter_car
    trial_id = await seed_trial(status="CONVERTED", expires_in_days=-30, count=50)
    before = await trial_count(trial_id)
    _as_user(app, use("PRO", trial_status="CONVERTED"))

    response = await client.post("/api/v1/simulate", json=_BODY)

    assert response.status_code == 200, response.text
    assert await trial_count(trial_id) == before
