"""Every route that can reach a solver refuses at the monthly cap, and only then.

Two routes could solve at 50/50 on the live build: POST /api/v1/lapsim/run (the
route the /14dof page uses) carried only a trial check, so an account at its cap
kept solving there while /lap-sim/simulate refused it, and nothing on that path
advanced the monthly counter; POST /api/v1/simulate/active had no quota check of
any kind and enqueued the job.

The gate is a dependency rather than a call at the top of the handler, and these
tests hold that shape: at the cap they post an empty body, which a route whose
check runs inside the handler answers with 422 because validation gets there
first. A 402 on an empty body can only come from a dependency that resolved
before the body was parsed.

The refusal tests also assert the solver was never reached. A gate that answers
402 after solving is a gate that spends the compute it claims to save.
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
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.security.auth import UserContext, verify_api_key

PLAN = "TRIAL"
# A TRIAL account is not in SIM_QUOTAS, so the guard falls back to the FREE allowance - which is
# why the live refusal reads "50/50 on the TRIAL plan".
QUOTA = SIM_QUOTAS.get(PLAN, SIM_QUOTAS["FREE"])


def _no_redis():
    """Production runs with Redis disabled in process, so the durable path is the one that counts."""
    return patch("suspensionlab.backend.core.redis_client.get_async_redis_conn", return_value=None)


@pytest.fixture
async def capped_app(monkeypatch):
    """The real app, with the meter and the lease store on one test engine."""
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
    maker = async_sessionmaker(engine, expire_on_commit=False)

    monkeypatch.setattr(db_core, "SessionLocal", maker)
    monkeypatch.setattr(inline_leases, "_session_factory", lambda: maker())

    user_id = uuid.uuid4()
    user = UserContext(
        user_id=str(user_id),
        plan=PLAN,
        email="at-the-cap@suspensionlab.test",
        name="At The Cap",
        onboarding_complete=True,
    )

    async def _db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db_dependency] = _db
    app.dependency_overrides[verify_api_key] = lambda: user

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, maker, user_id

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


def _solver_must_not_run(*_args, **_kwargs):
    raise AssertionError("the solver was invoked for a request the cap should have refused")


# ── POST /api/v1/lapsim/run, the route the /14dof page uses ──────────────────────────────────

@pytest.mark.asyncio
async def test_lapsim_run_refuses_at_the_cap_before_the_body_is_parsed(capped_app, monkeypatch):
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA)
    monkeypatch.setattr("suspensionlab.backend.api.routes.lap_sim_routes.solve_lap", _solver_must_not_run)

    with _no_redis():
        response = await client.post("/lapsim/run", json={})

    assert response.status_code == 402, response.text
    assert f"({QUOTA}/{QUOTA} on the {PLAN} plan" in response.json()["detail"]
    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
async def test_lapsim_run_below_the_cap_solves_and_debits_the_month(capped_app, monkeypatch):
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)
    payload = {
        "distances": [0.0, 50.0, 100.0, 150.0, 200.0],
        "curvatures": [0.0, 0.01, 0.0, -0.01, 0.0],
        "vehicle": {"mass": 780.0, "aero_cl": 2.0, "aero_cd": 0.9},
    }

    with _no_redis():
        response = await client.post("/lapsim/run", json=payload)

    assert response.status_code == 200, response.text
    assert await _count(maker, user_id) == QUOTA


# ── POST /api/v1/simulate/active ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_simulate_active_refuses_at_the_cap_and_enqueues_nothing(capped_app, monkeypatch):
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA)

    async def _must_not_enqueue(*_args, **_kwargs):
        raise AssertionError("a job was enqueued for a request the cap should have refused")

    monkeypatch.setattr(
        "suspensionlab.backend.services.simulation_service.SimulationService.enqueue_simulation",
        _must_not_enqueue,
    )

    with _no_redis():
        response = await client.post("/simulate/active", json={})

    assert response.status_code == 402, response.text
    assert f"({QUOTA}/{QUOTA} on the {PLAN} plan" in response.json()["detail"]
    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
async def test_simulate_active_below_the_cap_enqueues_and_debits_the_month(capped_app, monkeypatch):
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)
    enqueued = {}

    async def _enqueue(_cls, **kwargs):
        enqueued.update(kwargs)
        return str(uuid.uuid4())

    monkeypatch.setattr(
        "suspensionlab.backend.services.simulation_service.SimulationService.enqueue_simulation",
        classmethod(_enqueue),
    )

    with _no_redis():
        response = await client.post("/simulate/active", json={"params": {}})

    assert response.status_code == 202, response.text
    assert enqueued, "the job was not enqueued below the cap"
    assert await _count(maker, user_id) == QUOTA


# ── rejected means untouched, accepted means charged ─────────────────────────────────────────

_VALID_LAP = {
    "distances": [0.0, 50.0, 100.0, 150.0, 200.0],
    "curvatures": [0.0, 0.01, 0.0, -0.01, 0.0],
    "vehicle": {"mass": 780.0, "aero_cl": 2.0, "aero_cd": 0.9},
}


@pytest.mark.asyncio
async def test_a_body_validation_failure_one_run_short_answers_422_and_spends_nothing(capped_app):
    """The test that would have caught debit-on-entry.

    A typed body that cannot validate is rejected at 422 before the handler runs. A route that
    meters on the way past charges for it, and the user is one run closer to the cap with no
    answer to show. /simulate/active takes a typed model, so this is the 422 case.
    """
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)

    with _no_redis():
        response = await client.post("/simulate/active", json={"params": {"k_s": "not a number"}})

    assert response.status_code == 422, response.text
    assert await _count(maker, user_id) == QUOTA - 1


@pytest.mark.asyncio
async def test_a_rejected_lapsim_body_one_run_short_answers_400_and_spends_nothing(capped_app):
    """/lapsim/run takes an untyped dict, so its own input check rejects at 400, not 422.

    The status differs from the typed routes; the property does not - a rejected request must
    leave the counter exactly where it was.
    """
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)

    with _no_redis():
        response = await client.post("/lapsim/run", json={"distances": "not a list"})

    assert response.status_code == 400, response.text
    assert await _count(maker, user_id) == QUOTA - 1


@pytest.mark.asyncio
async def test_a_refused_concurrent_request_answers_429_and_spends_nothing(capped_app):
    """429 is the inline concurrency cap, and being refused for it must not cost a run either."""
    from suspensionlab.backend.core.inline_leases import inline_lease

    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)
    user = UserContext(user_id=str(user_id), plan=PLAN, email="a@b.c", name="A", onboarding_complete=True)

    with _no_redis():
        async with inline_lease(user=user, route="/lapsim/run"):
            response = await client.post("/lapsim/run", json=_VALID_LAP)

    assert response.status_code == 429, response.text
    assert await _count(maker, user_id) == QUOTA - 1


@pytest.mark.asyncio
async def test_the_slot_is_released_after_a_refusal_so_the_next_request_still_works(capped_app):
    """A refusal must not wedge the account.

    If a 422 or a 429 left the inline lease held, the account would answer 429 to every later
    request and be locked out of the product by one mistyped payload - invisible until someone
    reported it. Drive the failure paths, then prove an ordinary solve still goes through.
    """
    from suspensionlab.backend.core.inline_leases import inline_lease

    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 3)
    user = UserContext(user_id=str(user_id), plan=PLAN, email="a@b.c", name="A", onboarding_complete=True)

    with _no_redis():
        malformed = await client.post("/lapsim/run", json={"distances": "not a list"})
        async with inline_lease(user=user, route="/lapsim/run"):
            concurrent = await client.post("/lapsim/run", json=_VALID_LAP)
        recovered = await client.post("/lapsim/run", json=_VALID_LAP)

    assert malformed.status_code == 400, malformed.text
    assert concurrent.status_code == 429, concurrent.text
    assert recovered.status_code == 200, recovered.text
    assert await _count(maker, user_id) == QUOTA - 2


@pytest.mark.asyncio
async def test_the_run_that_reaches_the_cap_is_charged_and_the_next_one_is_refused(capped_app):
    """The boundary a user actually meets: the solve that lands on 50/50, then the next click."""
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)

    with _no_redis():
        first = await client.post("/lapsim/run", json=_VALID_LAP)
        second = await client.post("/lapsim/run", json=_VALID_LAP)

    assert first.status_code == 200, first.text
    assert second.status_code == 402, second.text
    assert f"({QUOTA}/{QUOTA} on the {PLAN} plan" in second.json()["detail"]
    assert await _count(maker, user_id) == QUOTA


@pytest.mark.asyncio
@pytest.mark.parametrize("alias", ["/lapsim/run", "/lap-sim/run", "/run"])
async def test_every_alias_refuses_and_charges_the_same_way(capped_app, alias):
    """Three URLs, one handler - and the page could reach any of them."""
    client, maker, user_id = capped_app
    await _seed(maker, user_id, QUOTA - 1)

    with _no_redis():
        allowed = await client.post(alias, json=_VALID_LAP)
        refused = await client.post(alias, json=_VALID_LAP)

    assert allowed.status_code == 200, allowed.text
    assert refused.status_code == 402, refused.text
    assert f"({QUOTA}/{QUOTA} on the {PLAN} plan" in refused.json()["detail"]
    assert await _count(maker, user_id) == QUOTA


# ── A principal whose id is not an account UUID ─────────────────────────────────────────────
#
# Found by CI on the first head of this branch: shard 2 failed
# tests/test_lapsim_unknown_track_is_refused.py with `assert 500 == 400`. The gate was correct and
# the ordering was correct - the request was refused before the body was looked at - and then the
# lease it now runs earlier called uuid.UUID() on the principal and raised, so the route answered
# 500 and never reached its own 400. Moving a check forward exposes what that check assumed about
# its inputs, and the lease assumed a UUID.
#
# The tempting fix is to skip the lease when the id is not a UUID. That fails open: a principal the
# cap cannot name would then solve uncapped, which is the hole this branch exists to close. So the
# lease refuses instead, with a sentence, and it does so inside `inline_leases` rather than in each
# caller - the assumption lives there, so the refusal has to as well, or the next route that takes
# a lease inherits the 500.

def _opaque_principal():
    """An authenticated principal whose id is not an account UUID.

    Real accounts carry UUIDs. This is the shape a mocked identity, a broken auth override or a
    future provider with opaque ids has - the same shape the unknown-track test used when CI caught
    this - and the gate must answer it with a refusal.
    """
    return UserContext(
        user_id="test-user-id",
        plan=PLAN,
        email="opaque@suspensionlab.test",
        name="Opaque",
        onboarding_complete=True,
        trial_status="ACTIVE",
    )


async def _usage_row_count(maker) -> int:
    from sqlalchemy import func, select

    async with maker() as session:
        return int((await session.execute(select(func.count()).select_from(UsageCounter))).scalar_one())


async def _lease_row_count(maker) -> int:
    from sqlalchemy import func, select

    async with maker() as session:
        return int((await session.execute(select(func.count()).select_from(InlineSolveLease))).scalar_one())


@pytest.mark.asyncio
async def test_a_principal_with_no_account_uuid_is_refused_with_a_sentence_not_a_crash(capped_app, monkeypatch):
    """403 and a message, never a 500 from inside the gate, and nothing spent."""
    from fastapi import HTTPException  # noqa: F401  (documents the shape the route must answer)
    from suspensionlab.backend.api.main import app

    client, maker, user_id = capped_app
    monkeypatch.setattr("suspensionlab.backend.api.routes.lap_sim_routes.solve_lap", _solver_must_not_run)
    # Both tables measured before the request, so the assertions below say "this request added
    # nothing" against a baseline rather than against a literal zero.
    usage_before = await _usage_row_count(maker)
    leases_before = await _lease_row_count(maker)
    app.dependency_overrides[verify_api_key] = lambda: _opaque_principal()
    try:
        with _no_redis():
            response = await client.post("/lapsim/run", json=_VALID_LAP)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)

    assert response.status_code == 403, response.text
    detail = response.json()["detail"]
    assert "could not be matched to an account" in detail
    assert "nothing was charged" in detail
    # Nothing was recorded for the unidentifiable principal, and no lease was left behind.
    assert await _usage_row_count(maker) == usage_before
    assert await _lease_row_count(maker) == leases_before


@pytest.mark.asyncio
async def test_the_lease_refuses_an_unidentifiable_principal_itself(capped_app):
    """The refusal lives in the lease, so every caller inherits it rather than remembering it."""
    from fastapi import HTTPException

    from suspensionlab.backend.core.inline_leases import UNIDENTIFIABLE_PRINCIPAL_DETAIL

    with _no_redis():
        with pytest.raises(HTTPException) as excinfo:
            await inline_leases.acquire_lease(user_id="test-user-id", plan=PLAN)

    assert excinfo.value.status_code == 403
    assert excinfo.value.detail == UNIDENTIFIABLE_PRINCIPAL_DETAIL


@pytest.mark.asyncio
async def test_the_inline_guard_on_the_other_routes_refuses_it_the_same_way(capped_app):
    """`inline_compute_guard` takes the same lease, so the 31 routes behind it are covered too.

    Before this, a non-UUID principal on any of those routes raised ValueError inside the guard on
    the deployed build, where Redis is disabled and the lease is the enforcement path.
    """
    from unittest.mock import MagicMock

    from fastapi import HTTPException

    from suspensionlab.backend.core.compute_governance import inline_compute_guard

    request = MagicMock()
    request.url.path = "/api/v1/kinematics/state"
    guard = inline_compute_guard(request=request, user=_opaque_principal())

    with _no_redis():
        with pytest.raises(HTTPException) as excinfo:
            await guard.__anext__()

    assert excinfo.value.status_code == 403
