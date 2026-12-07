"""One action, one charge.

A trial execution used to be counted per endpoint call. One press of "Solve Handling"
sends diagram, scenario, compare, and one more diagram for the bar-step card that
follows the first, so the 50-run trial dropped by four for a single press. A run is the
unit now:

* the first call of an action opens the run and carries the charge, and names it in the
  X-Run-Id response header,
* the calls that belong to the same action join it by id and are served without a
  second charge,
* a call that carries no run id opens, and pays for, a run of its own, so a direct API
  call is never free,
* a run id this account did not open is refused rather than treated as free, and a run
  that has been charged for its maximum number of computations is refused with 429
  rather than served unmetered,
* nothing is charged for a computation that raised.

The run id stays out of the response body: the body is the physics answer, and the route
cache promises two identical requests get byte-identical bodies.

The handlers are driven directly, the same way test_route_cache_handling.py does, with a
real database session so the run bookkeeping is the real thing.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.backend.services import trial_service

SETUP = {
    "m": 1300.0,
    "K_spring_f": 45000.0,
    "K_spring_r": 42000.0,
    "K_arb_f": 22000.0,
    "K_arb_r": 9000.0,
    "tw_f": 1.55,
    "tw_r": 1.53,
    "h_cg_s": 0.52,
    "a": 1.20,
    "b": 1.45,
}
SETUP_B = dict(SETUP, K_arb_r=14000.0)


def _trial_user() -> SimpleNamespace:
    return SimpleNamespace(
        user_id=str(uuid.uuid4()), plan="TRIAL", team_id=None, is_trial=True
    )


@pytest.fixture(autouse=True)
def clean_caches():
    for cache in (handling_routes._DIAGRAM_CACHE, handling_routes._SCENARIO_CACHE, handling_routes._COMPARE_CACHE):
        cache.clear()
    yield
    for cache in (handling_routes._DIAGRAM_CACHE, handling_routes._SCENARIO_CACHE, handling_routes._COMPARE_CACHE):
        cache.clear()


@pytest.fixture
def charges(monkeypatch):
    """Stand in for the quota read and count the executions that are recorded."""
    seen = {"assert": 0, "record": 0}

    async def fake_assert(db, user, action="simulate", delta=1):
        seen["assert"] += 1

    async def fake_record(db, user, action="simulate", delta=1):
        seen["record"] += 1

    monkeypatch.setattr(trial_service.TrialService, "assert_trial_access", fake_assert, raising=True)
    monkeypatch.setattr(trial_service.TrialService, "record_trial_usage", fake_record, raising=True)
    return seen


async def _diagram(db, run_id=None, user=None, params=None):
    req = handling_routes.HandlingDiagramRequest(**{"params": params or SETUP, "speed_kph": 100.0})
    response = Response()
    body = await handling_routes.get_handling_diagram(
        req=req, response=response, user=user or _trial_user(), db=db, run_id=run_id
    )
    return body, response.headers.get("x-run-id")


async def _scenario(db, run_id=None, user=None):
    req = handling_routes.HandlingScenarioRequest(**{"params": SETUP, "scenario_type": "step_steer", "v_kph": 100.0})
    response = Response()
    body = await handling_routes.run_handling_scenario(
        req=req, response=response, user=user or _trial_user(), db=db, run_id=run_id
    )
    return body, response.headers.get("x-run-id")


async def _compare(db, run_id=None, user=None):
    req = handling_routes.SetupComparisonRequest(**{"setup_a": SETUP, "setup_b": SETUP_B, "speed_kph": 100.0})
    response = Response()
    body = await handling_routes.compare_setups_endpoint(
        req=req, response=response, user=user or _trial_user(), db=db, run_id=run_id
    )
    return body, response.headers.get("x-run-id")


# ------------------------------------------------------------------ one press, one charge


async def test_the_four_calls_of_one_press_are_charged_once(db_session, charges):
    """Solve Handling is one request the customer made, whatever the page sends for it."""
    user = _trial_user()

    body, run_id = await _diagram(db_session, user=user)
    assert run_id, "the diagram names the run it opened"
    assert "run_id" not in body, "the run id is not part of the physics answer"
    assert charges["record"] == 1

    _, scenario_run = await _scenario(db_session, run_id=run_id, user=user)
    _, compare_run = await _compare(db_session, run_id=run_id, user=user)
    _, bar_step_run = await _diagram(
        db_session,
        run_id=run_id,
        user=user,
        params=dict(SETUP, K_arb_f=SETUP["K_arb_f"] + 5000.0),
    )

    assert charges["record"] == 1, "four calls, one press, one charge"
    assert scenario_run == compare_run == bar_step_run == run_id
    assert charges["assert"] == 4, "every call still asks whether the trial may run"


async def test_a_call_with_no_run_id_pays_for_its_own_run(db_session, charges):
    """Nothing is free: a caller that does not join a run opens one."""
    user = _trial_user()
    seen = set()
    for _ in range(4):
        _, run_id = await _diagram(db_session, user=user)
        seen.add(run_id)

    assert len(seen) == 4, "each call opened its own run"
    assert charges["record"] == 4


async def test_a_non_trial_account_is_not_metered_and_opens_no_run(db_session, charges):
    paid = SimpleNamespace(user_id=str(uuid.uuid4()), plan="PRO", team_id=None, is_trial=False)

    _, run_id = await _diagram(db_session, user=paid)

    assert run_id is None
    assert charges == {"assert": 0, "record": 0}


# ------------------------------------------------------------------ nothing for a failure


async def test_a_computation_that_raised_is_not_charged(db_session, charges, monkeypatch):
    real = handling_routes.compute_handling_diagram
    state = {"n": 0}

    def flaky(*args, **kwargs):
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("solver exploded")
        return real(*args, **kwargs)

    monkeypatch.setattr(handling_routes, "compute_handling_diagram", flaky, raising=True)

    with pytest.raises(HTTPException) as err:
        await _diagram(db_session)
    assert err.value.status_code == 500
    assert charges["record"] == 0, "a request that failed bills nothing"

    _, retry_run = await _diagram(db_session)
    assert retry_run
    assert charges["record"] == 1, "the retry is the run that was actually delivered"


async def test_an_expired_trial_is_refused_before_any_work_or_charge(db_session, monkeypatch):
    called = {"compute": 0, "record": 0}

    async def expired(db, user, action="simulate", delta=1):
        raise HTTPException(status_code=403, detail="Your 7-day evaluation period has expired.")

    async def record(db, user, action="simulate", delta=1):
        called["record"] += 1

    def must_not_run(*args, **kwargs):
        called["compute"] += 1
        raise AssertionError("the solver must not run for an expired trial")

    monkeypatch.setattr(trial_service.TrialService, "assert_trial_access", expired, raising=True)
    monkeypatch.setattr(trial_service.TrialService, "record_trial_usage", record, raising=True)
    monkeypatch.setattr(handling_routes, "compute_handling_diagram", must_not_run, raising=True)

    with pytest.raises(HTTPException) as err:
        await _diagram(db_session)

    assert err.value.status_code == 403
    assert called == {"compute": 0, "record": 0}


# ------------------------------------------------------------------ a run id is not a discount


async def test_a_run_id_this_account_did_not_open_is_refused(db_session, charges):
    with pytest.raises(HTTPException) as unknown:
        await _diagram(db_session, run_id=str(uuid.uuid4()))
    assert unknown.value.status_code == 400
    assert charges["record"] == 0

    _, mine = await _diagram(db_session)
    someone_else = _trial_user()
    with pytest.raises(HTTPException) as foreign:
        await _diagram(db_session, run_id=mine, user=someone_else)
    assert foreign.value.status_code == 400, "another account's run is not a free pass"
    assert charges["record"] == 1


async def test_a_run_serves_at_most_eight_computations(db_session, charges):
    user = _trial_user()
    _, run_id = await _diagram(db_session, user=user)  # call 1

    for _ in range(7):  # calls 2 to 8
        await _diagram(db_session, run_id=run_id, user=user)
    assert charges["record"] == 1

    with pytest.raises(HTTPException) as err:
        await _diagram(db_session, run_id=run_id, user=user)  # call 9
    assert err.value.status_code == 429
    assert charges["record"] == 1, "a refused call is not charged either"


# ------------------------------------------------------------------ plumbing


def test_the_run_id_is_a_declared_header_on_all_four_routes():
    """The page sends the id back in X-Run-Id, so every route that charges must take it."""
    from suspensionlab.backend.api.main import app

    spec = app.openapi()
    for path in ("/handling/diagram", "/handling/scenario", "/handling/compare", "/handling/sweep"):
        params = spec["paths"][path]["post"].get("parameters", [])
        declared = {(p.get("name"), p.get("in")) for p in params}
        assert ("X-Run-Id", "header") in declared, path
