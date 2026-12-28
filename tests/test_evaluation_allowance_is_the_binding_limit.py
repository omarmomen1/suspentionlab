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
    trial_count, trial_limit = 7, 50
    # No usage_counters row is the readable zero; this test is the unreadable case, so the read is
    # broken deliberately.
    await seed(trial_count=trial_count, trial_limit=trial_limit, monthly_used=0)
    from suspensionlab.backend.core import compute_governance

    async def _unreadable(*_a, **_k):
        return None

    # Patched where the allowance is built: `binding_allowance_for` reads the meter from this module.
    original = compute_governance.get_monthly_usage
    compute_governance.get_monthly_usage = _unreadable
    try:
        response = await client.get("/api/v1/trials/status")
    finally:
        compute_governance.get_monthly_usage = original

    assert response.status_code == 200, response.text
    allowance = response.json()["allowance"]
    assert allowance["monthly"]["used"] is None
    assert allowance["monthly"]["remaining"] is None
    assert allowance["binding"] == "trial"
    # Derived from the seeded pair, not a number typed here.
    assert allowance["remaining"] == trial_limit - trial_count


@pytest.mark.asyncio
async def test_the_workspace_payload_carries_the_same_allowance(evaluation, monkeypatch):
    """The page reads its trial numbers from /trials/workspace, not from /trials/status.

    #769 put the summary on /status only, so on the deployed build the endpoint said "0 left,
    monthly limit" while /evaluation still said "10 / 50 remaining". This pins the payload the page
    actually reads, so a summary that exists on one endpoint and not the other fails the suite.
    """
    client, seed = evaluation
    cap = simulation_quota_for_plan("TRIAL")
    await seed(trial_count=40, trial_limit=50, monthly_used=cap)

    from suspensionlab.backend.services.trial_service import TrialService

    async def _workspace(_db, _user):
        # The workspace service gathers vehicles, setups and history; none of that is under test
        # here. What is under test is whether the route attaches the summary to the trial block.
        return {"trial": {"simulation_run_count": 40, "simulation_run_limit": 50}, "vehicle": None}

    monkeypatch.setattr(TrialService, "get_evaluation_workspace", staticmethod(_workspace))

    response = await client.get("/api/v1/trials/workspace")

    assert response.status_code == 200, response.text
    allowance = response.json()["trial"]["allowance"]
    assert allowance["binding"] == "monthly", allowance
    assert allowance["remaining"] == 0
    assert allowance["limit"] == cap


@pytest.mark.asyncio
@pytest.mark.parametrize("trial_count,monthly_used", [(40, 50), (48, 0), (0, 0), (50, 50)])
async def test_both_payloads_state_the_same_allowance(evaluation, monkeypatch, trial_count, monthly_used):
    """Two endpoints feed one page. If they ever disagree, the page can show the wrong cap again."""
    client, seed = evaluation
    await seed(trial_count=trial_count, trial_limit=50, monthly_used=monthly_used)

    from suspensionlab.backend.services.trial_service import TrialService

    async def _workspace(_db, _user):
        return {"trial": {"simulation_run_count": trial_count, "simulation_run_limit": 50}}

    monkeypatch.setattr(TrialService, "get_evaluation_workspace", staticmethod(_workspace))

    status_allowance = (await client.get("/api/v1/trials/status")).json()["allowance"]
    workspace_allowance = (await client.get("/api/v1/trials/workspace")).json()["trial"]["allowance"]

    assert status_allowance == workspace_allowance
    assert status_allowance["remaining"] == min(
        status_allowance["trial"]["remaining"], status_allowance["monthly"]["remaining"]
    )


@pytest.mark.asyncio
async def test_the_usage_meter_reports_the_cap_that_refuses_first(evaluation):
    """The meter in the account menu is on every page, so it has to agree with the solver.

    It reported the trial counter for trial accounts, which was right only while the trial budget was
    the tighter cap. Measured on the deployed build: "Trial runs used 40/50" with ten showing as
    available, while the solver answered 402 at 50/50 on the same account in the same minute.
    """
    client, seed = evaluation
    cap = simulation_quota_for_plan("TRIAL")
    trial_count, trial_limit, monthly_used = 40, 50, cap
    await seed(trial_count=trial_count, trial_limit=trial_limit, monthly_used=monthly_used)
    # What the two caps leave, derived rather than typed: the smaller of the budget and the month.
    expected_remaining = max(0, min(trial_limit - trial_count, cap - monthly_used))

    response = await client.get("/api/v1/usage")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meter"] == "monthly", body
    assert body["remaining"] == expected_remaining
    assert body["quota"] == cap
    assert body["sims_used"] == monthly_used


@pytest.mark.asyncio
async def test_the_usage_meter_reports_the_trial_budget_when_that_is_the_tighter_cap(evaluation):
    client, seed = evaluation
    trial_count, trial_limit = 48, 50
    await seed(trial_count=trial_count, trial_limit=trial_limit, monthly_used=0)

    response = await client.get("/api/v1/usage")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meter"] == "trial", body
    assert body["remaining"] == trial_limit - trial_count
    assert body["quota"] == trial_limit


@pytest.mark.asyncio
@pytest.mark.parametrize("trial_count,monthly_used", [(40, 50), (48, 0), (0, 0), (50, 50)])
async def test_every_payload_agrees_on_what_is_left(
    evaluation, monkeypatch, trial_count, monthly_used
):
    """Three payloads, one page each, one gate. If they disagree the product lies somewhere."""
    client, seed = evaluation
    await seed(trial_count=trial_count, trial_limit=50, monthly_used=monthly_used)

    from suspensionlab.backend.services.trial_service import TrialService

    async def _workspace(_db, _user):
        return {"trial": {"simulation_run_count": trial_count, "simulation_run_limit": 50}}

    monkeypatch.setattr(TrialService, "get_evaluation_workspace", staticmethod(_workspace))

    status_allowance = (await client.get("/api/v1/trials/status")).json()["allowance"]
    workspace_allowance = (await client.get("/api/v1/trials/workspace")).json()["trial"]["allowance"]
    usage = (await client.get("/api/v1/usage")).json()

    assert status_allowance == workspace_allowance == usage["allowance"]
    assert usage["remaining"] == status_allowance["remaining"]
    assert usage["meter"] == status_allowance["binding"]
    assert status_allowance["remaining"] == min(
        status_allowance["trial"]["remaining"], status_allowance["monthly"]["remaining"]
    )
