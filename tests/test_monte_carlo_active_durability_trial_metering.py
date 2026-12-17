"""Monte-carlo, active and durability spend the trial's evaluation budget.

Measured on master b56a7eda, on a TRIAL account created inside this test and driven through the
real app with a real request per route. Two counters matter and both were read before and after
each press: ``trials.simulation_run_count`` (the 50-run evaluation budget) and the ``usage_counters``
row for the month (the monthly meter the plan quota is enforced on).

    route                          status   evaluation budget   monthly meter
    POST /api/v1/simulate          200      0 -> 1              0 -> 1     (quarter-car, fixed in #759)
    POST /api/v1/simulate/monte-carlo  202  0 -> 0              0 -> 0
    POST /api/v1/simulate/active   202      0 -> 0              0 -> 1
    POST /api/v1/simulate/durability   200  0 -> 0              0 -> 1
    POST /api/v1/simulate/durability/async 202  0 -> 0          0 -> 1

So a trial account could run three of the four solvers without spending the budget it is sold on,
and every press widened the gap between the two counters by one. The quarter-car route is the
control: #759 gave it the charge through ``SimulationService.execute_or_enqueue``, and it is
exercised here so a regression there fails here too.

Why it happened is in the code, not in a guess. ``SimulationService.enqueue_simulation`` carried a
trial block that passed a plain dict to ``TrialService.assert_trial_access``, which reads
ATTRIBUTES, so every field came back None and the block was a silent no-op. It was removed on 14
December rather than threaded through four routes the night before a release, and the three routes
that reach that method - monte-carlo, active and durability - were left charging nothing from the
evaluation budget. Durability's synchronous route does not go through the service at all; it
computes in-request behind ``inline_compute_guard``, which is a monthly meter and nothing else.

These tests assert behaviour, not the shape of a decorator: a real request is posted to the real app
and the two counters are read out of the database. They fail on master with

    assert 0 == (0 + 1)   # the evaluation budget was never spent

and pass with the fix, for every route in the table above.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from suspensionlab.backend.core.compute_governance import SIM_QUOTAS, get_monthly_usage
from suspensionlab.backend.database.models.inline_solve_lease import InlineSolveLease
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import UserContext, verify_api_key

#: The routes the evaluation budget was missing from, plus the quarter-car route as the control.
#: A TRIAL principal is not in SIM_QUOTAS, so the monthly cap falls back to the FREE allowance (50).
ROUTES = {
    "/api/v1/simulate": {"params": {}, "profile": {}},
    "/api/v1/simulate/monte-carlo": {"params": {}, "profile": {}, "iterations": 20},
    "/api/v1/simulate/active": {"params": {}},
    "/api/v1/simulate/durability": {},
    "/api/v1/simulate/durability/async": {},
}

#: The synchronous durability route solves in-request (about eight seconds). Every test below except
#: the first replaces that solve with a stub, because the charge is what is being measured, not the
#: physics - the same reason #759 stubbed the job runner.
_DURABILITY_SYNC = "/api/v1/simulate/durability"


def _no_redis():
    """Production runs with Redis disabled in process, so the durable path is the one that counts."""
    return patch("suspensionlab.backend.core.redis_client.get_async_redis_conn", return_value=None)


@pytest.fixture
async def app_with_trial(monkeypatch):
    """The real app, with the trial, job, meter and lease tables on one test engine."""
    from suspensionlab.backend.api.main import app
    from suspensionlab.backend.core import inline_leases
    from suspensionlab.backend.database import core as db_core
    from suspensionlab.backend.database.core import get_db_dependency
    from suspensionlab.backend.workers import unified_worker

    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        for table in (
            Trial.__table__,
            JobRecord.__table__,
            UsageCounter.__table__,
            InlineSolveLease.__table__,
            User.__table__,
        ):
            await conn.run_sync(table.create)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    # The two places a route meters through a session it opens itself rather than the request's.
    monkeypatch.setattr(db_core, "SessionLocal", maker)
    monkeypatch.setattr(inline_leases, "_session_factory", lambda: maker())

    # The job itself is not what these tests are about: the charge happens before the job exists,
    # and the job's execution is stubbed so the test measures metering, not physics. It is marked
    # COMPLETED because a job left PENDING is a live concurrency slot, and the next press would then
    # be refused for concurrency before the budget was consulted.
    async def _stub_run_job(job_id=None, *_args, **_kwargs):
        if job_id is not None:
            async with maker() as session:
                await session.execute(
                    update(JobRecord).where(JobRecord.id == uuid.UUID(str(job_id))).values(status="COMPLETED")
                )
                await session.commit()
        return {"status": "COMPLETED"}

    monkeypatch.setattr(unified_worker, "_run_job_async", _stub_run_job)
    # No Redis: the services then take their in-process path instead of an enqueue.
    monkeypatch.delenv("REDIS_URL", raising=False)

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    def _principal(plan: str, trial_status: str = "ACTIVE", expires_in_days: int = 7) -> UserContext:
        return UserContext(
            user_id=str(user_id),
            plan=plan,
            email=f"{plan.lower()}@suspensionlab.test",
            name=plan.title(),
            onboarding_complete=True,
            organization_id=str(org_id),
            org_role="ORG_ADMIN",
            is_trial=(plan == "TRIAL"),
            trial_status=trial_status,
        )

    async def _seed(
        plan: str,
        trial_status: str = "ACTIVE",
        expires_in_days: int = 7,
        trial_count: int = 0,
        monthly: int = 0,
    ) -> None:
        from suspensionlab.backend.core.compute_governance import _month_key

        async with maker() as session:
            session.add(
                User(
                    id=user_id,
                    email=f"{plan.lower()}@suspensionlab.test",
                    password_hash="x",
                    name=plan.title(),
                    plan=plan,
                    organization_id=org_id,
                    onboarding_complete=True,
                )
            )
            session.add(
                Trial(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    user_id=user_id,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=expires_in_days),
                    status=trial_status,
                    simulation_run_count=trial_count,
                    simulation_run_limit=50,
                )
            )
            if monthly:
                session.add(UsageCounter(user_id=user_id, month=_month_key(), count=monthly))
            await session.commit()

    async def _trial_count() -> int:
        async with maker() as session:
            row = (await session.execute(select(Trial).where(Trial.user_id == user_id))).scalar_one()
            return int(row.simulation_run_count)

    async def _monthly_count() -> int:
        async with maker() as session:
            with _no_redis():
                return await get_monthly_usage(str(user_id), db=session)

    async def _job_count() -> int:
        from sqlalchemy import func

        async with maker() as session:
            return int(
                (await session.execute(select(func.count()).select_from(JobRecord))).scalar_one()
            )

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, app, _principal, _seed, _trial_count, _monthly_count, _job_count

    app.dependency_overrides.pop(get_db_dependency, None)
    app.dependency_overrides.pop(verify_api_key, None)
    await engine.dispose()


def _use(app, user: UserContext) -> None:
    app.dependency_overrides[verify_api_key] = lambda: user


@pytest.mark.asyncio
@pytest.mark.parametrize("route", list(ROUTES))
async def test_each_solver_route_spends_exactly_one_evaluation_run(app_with_trial, route):
    """The behaviour that was missing: one press, one evaluation run, and one monthly run.

    Before the fix the three routes in the gap answered 200/202 and left
    ``trials.simulation_run_count`` exactly where it was, so the 50-run evaluation had no ceiling on
    any of them.
    """
    client, app, principal, seed, trial_count, monthly_count, _jobs = app_with_trial
    await seed("TRIAL")
    _use(app, principal("TRIAL"))
    before_trial = await trial_count()
    before_month = await monthly_count()

    with _no_redis():
        response = await client.post(route, json=ROUTES[route])

    assert response.status_code in (200, 202), response.text
    assert await trial_count() == before_trial + 1
    # Both counters, one press: the gap between them does not widen.
    assert await monthly_count() == before_month + 1


@pytest.mark.asyncio
@pytest.mark.parametrize("route", list(ROUTES))
async def test_an_expired_trial_is_refused_and_spends_no_evaluation_run(app_with_trial, route):
    """Before the fix these answered 200/202 and solved for a trial that had already ended."""
    client, app, principal, seed, trial_count, monthly_count, _jobs = app_with_trial
    await seed("TRIAL", trial_status="EXPIRED", expires_in_days=-1)
    _use(app, principal("TRIAL", trial_status="EXPIRED"))
    before_trial = await trial_count()

    with _no_redis():
        response = await client.post(route, json=ROUTES[route])

    assert response.status_code == 403, response.text
    assert "evaluation" in response.text.lower() or "expired" in response.text.lower()
    assert await trial_count() == before_trial


@pytest.mark.asyncio
async def test_an_expired_trial_is_not_answered_with_a_500(app_with_trial):
    """The refusal has to reach the caller as itself.

    The durability routes wrapped their whole body in ``except Exception``, which turns the trial's
    403 into a 500 and a generic sentence - the failure mode tests/test_route_refusals_reach_the_caller.py
    exists for.
    """
    client, app, principal, seed, *_ = app_with_trial
    await seed("TRIAL", trial_status="EXPIRED", expires_in_days=-1)
    _use(app, principal("TRIAL", trial_status="EXPIRED"))

    with _no_redis():
        response = await client.post("/api/v1/simulate/durability/async", json={})

    assert response.status_code == 403, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("route", list(ROUTES))
async def test_a_paid_account_with_a_leftover_trial_row_is_not_refused(app_with_trial, monkeypatch, route):
    """The scoping that stops this fix from turning a paying customer away.

    ``assert_trial_access`` refuses any account that carries a trial row, and a CONVERTED row reads
    as expired, so enforcing this for everyone would refuse a PRO customer for a trial they have
    already left. Production carries exactly one such row.
    """
    client, app, principal, seed, trial_count, _monthly, _jobs = app_with_trial
    if route == _DURABILITY_SYNC:
        from suspensionlab.backend.api.routes import durability_routes

        # A stand-in answer: this test is about the account being served, not about the physics.
        monkeypatch.setattr(
            durability_routes,
            "_compute_durability",
            lambda req: durability_routes.DurabilityResult(
                road_class=req.road_class,
                road_label="Average Road",
                speed_kph=req.speed_kph,
                rms_body_accel=0.0,
                rms_body_accel_wk=0.0,
                vdv=0.0,
                peak_susp_travel_mm=0.0,
                rms_susp_travel_mm=0.0,
                rms_tire_load_n=0.0,
                durability_score=0,
                comfort_rating="",
                iso_2631_class="",
                components=[],
                summary="",
                worst_component="",
                best_range_index=0.0,
                best_range_km=0.0,
                life_index_disclaimer="",
                life_index_unit="",
            ),
        )

    await seed("PRO", trial_status="CONVERTED", expires_in_days=-30, trial_count=50)
    _use(app, principal("PRO", trial_status="CONVERTED"))
    before = await trial_count()

    with _no_redis():
        response = await client.post(route, json=ROUTES[route])

    assert response.status_code in (200, 202), response.text
    assert await trial_count() == before


@pytest.mark.asyncio
async def test_the_last_evaluation_run_is_spent_and_the_next_press_is_refused(app_with_trial):
    """The boundary a trial actually meets: the run that lands on 50/50, then the next press.

    A counter that only ever increments is not a budget. The second press is refused and creates no
    job, so nothing ran for free.
    """
    client, app, principal, seed, trial_count, _monthly, job_count = app_with_trial
    await seed("TRIAL", trial_count=49)
    _use(app, principal("TRIAL"))

    # The active route rather than monte-carlo: monte-carlo also carries a concurrency gate, and a
    # job left PENDING by the stubbed worker would answer 429 before the budget was consulted. Here
    # the second press reaches the evaluation budget itself.
    route = "/api/v1/simulate/active"
    with _no_redis():
        last = await client.post(route, json=ROUTES[route])
        jobs_after_last = await job_count()
        refused = await client.post(route, json=ROUTES[route])

    assert last.status_code == 202, last.text
    assert await trial_count() == 50
    assert refused.status_code == 403, refused.text
    assert await trial_count() == 50
    assert await job_count() == jobs_after_last, "a refused press enqueued a job"


@pytest.mark.asyncio
async def test_monte_carlo_refuses_at_the_monthly_cap(app_with_trial, monkeypatch):
    """The monthly half of the same route.

    Monte-carlo carried ``assert_can_run_job``, which is a concurrency gate, not a meter: it read no
    counter and wrote none, so a paid account was unlimited here. It now refuses at the cap before
    the body is parsed and charges one run once the job is accepted.
    """
    client, app, principal, seed, _trial, monthly_count, _jobs = app_with_trial
    from suspensionlab.backend.services import simulation_service

    async def _must_not_enqueue(*_args, **_kwargs):
        raise AssertionError("a job was enqueued for a request the cap should have refused")

    monkeypatch.setattr(
        simulation_service.SimulationService, "enqueue_simulation", staticmethod(_must_not_enqueue)
    )
    await seed("PRO", trial_status="CONVERTED", expires_in_days=-30, trial_count=50, monthly=SIM_QUOTAS["PRO"])
    _use(app, principal("PRO", trial_status="CONVERTED"))
    before = await monthly_count()

    with _no_redis():
        response = await client.post("/api/v1/simulate/monte-carlo", json=ROUTES["/api/v1/simulate/monte-carlo"])

    assert response.status_code == 402, response.text
    assert f"({SIM_QUOTAS['PRO']}/{SIM_QUOTAS['PRO']} on the PRO plan" in response.json()["detail"]
    assert await monthly_count() == before


@pytest.mark.asyncio
async def test_a_durability_solve_that_fails_costs_no_evaluation_run(app_with_trial, monkeypatch):
    """The evaluation run is spent when an answer exists, not when the request arrives.

    A TRIAL account whose solve raises is charged nothing from the evaluation budget - the same rule
    the monthly meter beside it follows, and the reason the charge is recorded after the solve.
    """
    client, app, principal, seed, trial_count, _monthly, _jobs = app_with_trial
    from suspensionlab.backend.api.routes import durability_routes

    def _boom(req):
        raise RuntimeError("solver blew up")

    monkeypatch.setattr(durability_routes, "_compute_durability", _boom)
    await seed("TRIAL")
    _use(app, principal("TRIAL"))
    before = await trial_count()

    with _no_redis():
        response = await client.post(_DURABILITY_SYNC, json=ROUTES[_DURABILITY_SYNC])

    assert response.status_code == 500, response.text
    assert await trial_count() == before
