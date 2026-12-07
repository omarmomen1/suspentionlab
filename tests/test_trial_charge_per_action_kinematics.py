"""One action, one charge, on the kinematics page too.

The handling routes were the first place a trial was charged per endpoint call. The
kinematics page had the same shape in two places: a sweep and the motion-ratio field it
asks for afterwards, and comparison mode's A/B comparison plus the Setup B sweep that
feeds the overlay. Both pairs are one request the customer made, so both are one run:

* the first call of an action opens the run and names it in the X-Run-Id response
  header; the call that belongs to the same action joins it by id and is served without
  a second charge,
* a call that carries no run id opens, and pays for, a run of its own, so the motion-ratio
  field is no longer the one solver path served unmetered,
* a run id this account did not open is refused rather than treated as free,
* nothing is charged for a computation that raised. The kinematics routes used to record
  the charge before running the solver, so a failed sweep still billed the trial.

The handlers are driven directly, with a real database session, the same way
test_trial_charge_per_action.py drives the handling ones.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response

from suspensionlab.backend.api.routes import kinematics_routes
from suspensionlab.backend.services import trial_service

HARD_POINTS = dict(kinematics_routes.DEFAULT_HARDPOINTS)
SHIMMED = dict(HARD_POINTS, LWO=[0.0, HARD_POINTS["LWO"][1] + 5.0, HARD_POINTS["LWO"][2]])

SWEEP = {"z_min_mm": -10.0, "z_max_mm": 10.0, "n_steps": 5}


def _trial_user() -> SimpleNamespace:
    return SimpleNamespace(
        user_id=str(uuid.uuid4()), plan="TRIAL", team_id=None, is_trial=True
    )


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


async def _solve(db, run_id=None, user=None):
    req = kinematics_routes.KinematicsSolveRequest(**SWEEP)
    response = Response()
    body = await kinematics_routes.solve(
        req=req, response=response, user=user or _trial_user(), db=db, run_id=run_id
    )
    return body, response.headers.get("x-run-id")


async def _mr_field(db, run_id=None, user=None):
    req = kinematics_routes.SteerGridRequest(
        z_min_mm=-10.0, z_max_mm=10.0, n_bump=3, n_steer=3
    )
    response = Response()
    body = await kinematics_routes.steer_grid(
        req=req, response=response, user=user or _trial_user(), db=db, run_id=run_id
    )
    return body, response.headers.get("x-run-id")


async def _compare(db, run_id=None, user=None):
    req = kinematics_routes.KinematicsCompareRequest(
        setup_a={"name": "A", "hardpoints": HARD_POINTS},
        setup_b={"name": "B", "hardpoints": SHIMMED},
        **SWEEP,
    )
    response = Response()
    body = await kinematics_routes.compare_setups_endpoint(
        req=req, response=response, user=user or _trial_user(), db=db, run_id=run_id
    )
    return body, response.headers.get("x-run-id")


# ------------------------------------------------------------------ one press, one charge


async def test_the_sweep_and_its_motion_ratio_field_are_charged_once(db_session, charges):
    """Recompute Sweep is one press, whatever the page sends for it."""
    user = _trial_user()

    body, run_id = await _solve(db_session, user=user)
    assert run_id, "the sweep names the run it opened"
    assert charges["record"] == 1

    field, field_run = await _mr_field(db_session, run_id=run_id, user=user)
    assert field["motion_ratio"], "the field is still the real field"
    assert field_run == run_id, "the field joined the sweep's run"
    assert charges["record"] == 1, "two calls, one press, one charge"
    assert charges["assert"] == 2, "every call still asks whether the trial may run"


async def test_the_motion_ratio_field_alone_pays_for_its_own_run(db_session, charges):
    """The MR field used to be the one solver path in the app that charged nothing."""
    _, first = await _mr_field(db_session)
    _, second = await _mr_field(db_session)

    assert first and second and first != second, "each call opened its own run"
    assert charges["record"] == 2


async def test_comparison_mode_and_the_setup_b_sweep_are_charged_once(db_session, charges):
    """Toggling comparison mode is one action; the page answers it with two calls."""
    user = _trial_user()

    _, run_id = await _compare(db_session, user=user)
    assert run_id
    assert charges["record"] == 1

    _, solve_run = await _solve(db_session, run_id=run_id, user=user)
    assert solve_run == run_id
    assert charges["record"] == 1, "the Setup B sweep rides the comparison's run"


async def test_a_run_id_this_account_did_not_open_is_refused(db_session, charges):
    with pytest.raises(HTTPException) as err:
        await _solve(db_session, run_id=str(uuid.uuid4()))

    assert err.value.status_code == 400
    assert charges["record"] == 0


async def test_a_paid_account_opens_no_run_and_is_not_metered(db_session, charges):
    paid = SimpleNamespace(user_id=str(uuid.uuid4()), plan="PRO", team_id=None, is_trial=False)

    _, run_id = await _solve(db_session, user=paid)

    assert run_id is None
    assert charges == {"assert": 0, "record": 0}


# ------------------------------------------------------------------ nothing for a failure


async def test_a_sweep_that_raised_bills_nothing(db_session, charges, monkeypatch):
    """The routes used to record the charge before running the solver."""

    def broken(*args, **kwargs):
        raise RuntimeError("solver exploded")

    monkeypatch.setattr(kinematics_routes, "solve_kinematics", broken, raising=True)

    with pytest.raises(HTTPException) as err:
        await _solve(db_session)
    assert err.value.status_code == 422
    assert charges["record"] == 0, "a sweep that failed bills nothing"


async def test_an_expired_trial_is_refused_before_the_solver_runs(db_session, monkeypatch):
    called = {"solved": 0}

    async def expired(db, user, action="simulate", delta=1):
        raise HTTPException(status_code=403, detail="Your 7-day evaluation period has expired.")

    def must_not_run(*args, **kwargs):
        called["solved"] += 1
        raise AssertionError("the solver must not run for an expired trial")

    monkeypatch.setattr(trial_service.TrialService, "assert_trial_access", expired, raising=True)
    monkeypatch.setattr(kinematics_routes, "solve_kinematics", must_not_run, raising=True)

    with pytest.raises(HTTPException) as err:
        await _solve(db_session)
    assert err.value.status_code == 403
    assert called["solved"] == 0
