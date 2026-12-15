"""The evaluation page states the allowance the gate will actually enforce.

Measured on the deployed build 15 Dec 2026, same account, same minute: /evaluation showed
"SIMULATIONS LEFT 10 / 50" from the trial budget while the solver refused with "Monthly simulation
quota reached (50/50 on the TRIAL plan for 2026-12)". A trial account carries both caps and they are
counted separately, so a page that shows only the trial budget can offer runs the solver refuses on
the first press. At the time of the measurement ten of the 38 active trials had the monthly counter
ahead of the trial counter, and five were at the monthly cap while only two had spent the trial
budget.

These tests pin both directions of the drift against the endpoint the page reads, and pin the
invariant that makes the contradiction impossible: the stated allowance is the smaller of the two.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core.compute_governance import _month_key, simulation_quota_for_plan
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.security.auth import UserContext, verify_api_key


@pytest.fixture
async def evaluation(monkeypatch):
    """The real app, with the trial and usage tables on one test engine, and no Redis."""
    from suspensionlab.backend.api.main import app
    from suspensionlab.backend.database.core import get_db_dependency

    # The suite's autouse Redis mock always misses, which would make every month look empty and
    # hide the very cap these tests are about. The durable counter is the one under test.
    monkeypatch.setattr("suspensionlab.backend.core.redis_client.get_async_redis_conn", lambda: None)
    monkeypatch.delenv("REDIS_URL", raising=False)

    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Trial.__table__.create)
        await conn.run_sync(UsageCounter.__table__.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    async def _seed(trial_count: int, trial_limit: int, monthly_used: int | None) -> None:
        async with maker() as session:
            session.add(
                Trial(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    user_id=user_id,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                    status="ACTIVE",
                    simulation_run_count=trial_count,
                    simulation_run_limit=trial_limit,
                )
            )
            if monthly_used is not None:
                session.add(UsageCounter(user_id=user_id, month=_month_key(), count=monthly_used))
            await session.commit()

    user = UserContext(
        user_id=str(user_id),
        plan="TRIAL",
        email="trial@suspensionlab.test",
        name="Trial",
        onboarding_complete=True,
        organization_id=str(org_id),
        is_trial=True,
        trial_status="ACTIVE",
    )
    app.dependency_overrides[verify_api_key] = lambda: user

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, _seed

    app.dependency_overrides.pop(get_db_dependency, None)
    app.dependency_overrides.pop(verify_api_key, None)
    await engine.dispose()


@pytest.mark.asyncio
async def test_the_page_states_the_monthly_cap_when_that_is_what_will_refuse(evaluation):
    """The measured case: 10 left on the trial budget, the monthly meter spent, solver refuses."""
    client, seed = evaluation
    cap = simulation_quota_for_plan("TRIAL")
    await seed(trial_count=40, trial_limit=50, monthly_used=cap)

    response = await client.get("/api/v1/trials/status")

    assert response.status_code == 200, response.text
    body = response.json()
    allowance = body["allowance"]
    assert allowance["binding"] == "monthly", allowance
    # Zero runs left is what the solver will do to the next press; the trial budget's 10 is not.
    assert allowance["remaining"] == 0
    assert allowance["limit"] == cap
    assert allowance["monthly"]["remaining"] == 0
    assert allowance["trial"]["remaining"] == 10


@pytest.mark.asyncio
async def test_the_page_states_the_evaluation_budget_when_the_month_has_just_reset(evaluation):
    """The other direction: monthly meter reset on the 1st, the evaluation budget nearly spent."""
    client, seed = evaluation
    await seed(trial_count=48, trial_limit=50, monthly_used=0)

    response = await client.get("/api/v1/trials/status")

    assert response.status_code == 200, response.text
    allowance = response.json()["allowance"]
    assert allowance["binding"] == "trial", allowance
    assert allowance["remaining"] == 2
    assert allowance["limit"] == 50
    assert allowance["monthly"]["remaining"] == simulation_quota_for_plan("TRIAL")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "trial_count,trial_limit,monthly_used",
    [
        (0, 50, 0),  # a fresh trial, both caps untouched
        (0, 50, 50),  # monthly spent, budget untouched: the page must say 0
        (40, 50, 50),  # the measured case
        (49, 50, 0),  # month just reset, budget nearly spent: the page must say 1
        (25, 50, 30),  # monthly ahead but neither spent
        (50, 50, 50),  # both spent
    ],
)
async def test_the_stated_allowance_is_always_the_smaller_of_the_two(
    evaluation, trial_count, trial_limit, monthly_used
):
    """The invariant. If these ever disagree again, the page is advertising runs it cannot honour."""
    client, seed = evaluation
    await seed(trial_count=trial_count, trial_limit=trial_limit, monthly_used=monthly_used)

    response = await client.get("/api/v1/trials/status")

    assert response.status_code == 200, response.text
    allowance = response.json()["allowance"]
    expected = min(allowance["trial"]["remaining"], allowance["monthly"]["remaining"])
    assert allowance["remaining"] == expected, (
        f"trial {trial_count}/{trial_limit} monthly {monthly_used}: "
        f"stated {allowance['remaining']}, smaller cap is {expected}"
    )
    # And it names the cap that produced that number.
    named = allowance["trial"]["remaining"] if allowance["binding"] == "trial" else allowance["monthly"]["remaining"]
    assert named == allowance["remaining"], allowance


@pytest.mark.asyncio
async def test_an_unreadable_monthly_meter_does_not_claim_a_number(evaluation):
    """A meter nobody can read is not an empty month: say unknown rather than show a full allowance."""
    client, seed = evaluation
    # No usage_counters row is the readable zero; this test is the unreadable case, so the read is
    # broken deliberately.
    await seed(trial_count=7, trial_limit=50, monthly_used=0)
    from suspensionlab.backend.api.routes import trial_routes

    async def _unreadable(*_a, **_k):
        return None

    # Patched where the route looks it up: trial_routes imported the name directly.
    original = trial_routes.get_monthly_usage
    trial_routes.get_monthly_usage = _unreadable
    try:
        response = await client.get("/api/v1/trials/status")
    finally:
        trial_routes.get_monthly_usage = original

    assert response.status_code == 200, response.text
    allowance = response.json()["allowance"]
    assert allowance["monthly"]["used"] is None
    assert allowance["monthly"]["remaining"] is None
    assert allowance["binding"] == "trial"
    assert allowance["remaining"] == 43
