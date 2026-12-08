"""A refusal the route already makes has to reach the caller as itself.

Every route here refuses something and states why: an expired trial, a spent quota, an impossible
car. Each refusal is an HTTPException with a status and a sentence. What used to happen is that a
catch-all further out caught it and replaced it with a 500 and a generic message, so the user read
"Failed creating question" or "Internal simulation error" instead of the limit they had hit. One of
those makes them retry; the other makes them buy.

Each test forces a refusal inside the route's guarded block and asserts that same refusal comes back
out. All five fail on master, where the catch-all turns it into a 500.

quarter_car is not exercised here and does not need to be: it already carried `except HTTPException:
raise` on master, so there is nothing there to fix.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import correlation_routes, question_routes
from suspensionlab.backend.api.routes.simulate import active, monte_carlo, sweep
from suspensionlab.backend.services import quota
from suspensionlab.backend.services.simulation_service import SimulationService
from suspensionlab.backend.services.trial_service import TrialService

USER = SimpleNamespace(user_id="user-test", plan="TRIAL", team_id=None, organization_id=None)


def _limit() -> HTTPException:
    return HTTPException(status_code=403, detail="Your 7-day evaluation period has expired.")


def _quota() -> HTTPException:
    return HTTPException(status_code=402, detail="Trial simulation limit reached (50/50 runs used).")


def _patch_trial(monkeypatch):
    async def refuse(db, user, action="simulate", delta=1):
        raise _limit()

    monkeypatch.setattr(TrialService, "assert_trial_access", staticmethod(refuse), raising=True)


def _patch_quota_to_pass(monkeypatch):
    """The quota check runs before the guarded block in monte_carlo and sweep.

    Left alone it refuses first, outside the guard, which would make those two tests pass on master
    for a reason that has nothing to do with the guard. It is stepped aside so the refusal lands
    inside the block the guard protects.
    """

    async def allow(user, db):
        return None

    monkeypatch.setattr(quota, "assert_can_run_job", allow, raising=True)


class _Req:
    """Stands in for any of the simulate request models: the routes only call model_dump()."""

    grid_res = 5

    def model_dump(self, *args, **kwargs):
        return {}


def _refuse_enqueue(monkeypatch, method: str):
    async def refuse(**kwargs):
        raise _quota()

    monkeypatch.setattr(SimulationService, method, staticmethod(refuse), raising=True)


def test_creating_a_question_reports_the_trial_limit_rather_than_a_failure(monkeypatch):
    _patch_trial(monkeypatch)

    with pytest.raises(HTTPException) as raised:
        asyncio.run(question_routes.create_question_endpoint(SimpleNamespace(), user=USER, db=None))

    assert raised.value.status_code == 403
    assert "evaluation period has expired" in raised.value.detail


def test_investigating_an_event_reports_the_trial_limit_rather_than_a_failure(monkeypatch):
    _patch_trial(monkeypatch)

    with pytest.raises(HTTPException) as raised:
        asyncio.run(correlation_routes.investigate_event_endpoint(SimpleNamespace(), user=USER, db=None))

    assert raised.value.status_code == 403
    assert "evaluation period has expired" in raised.value.detail


def test_investigating_a_residual_reports_the_trial_limit_rather_than_a_failure(monkeypatch):
    _patch_trial(monkeypatch)

    with pytest.raises(HTTPException) as raised:
        asyncio.run(
            correlation_routes.investigate_residual_endpoint(SimpleNamespace(), user=USER, db=None)
        )

    assert raised.value.status_code == 403
    assert "evaluation period has expired" in raised.value.detail


def test_an_active_simulation_reports_a_refusal_from_the_enqueue_path(monkeypatch):
    _refuse_enqueue(monkeypatch, "enqueue_simulation")

    with pytest.raises(HTTPException) as raised:
        asyncio.run(active.simulate_active(_Req(), user=USER, db=None))

    assert raised.value.status_code == 402
    assert "Trial simulation limit reached" in raised.value.detail


def test_a_monte_carlo_simulation_reports_a_refusal_from_the_enqueue_path(monkeypatch):
    _patch_quota_to_pass(monkeypatch)
    _refuse_enqueue(monkeypatch, "enqueue_simulation")

    with pytest.raises(HTTPException) as raised:
        asyncio.run(monte_carlo.simulate_monte_carlo(_Req(), user=USER, db=None))

    assert raised.value.status_code == 402
    assert "Trial simulation limit reached" in raised.value.detail


def test_a_sweep_reports_a_refusal_from_the_execute_path(monkeypatch):
    _patch_quota_to_pass(monkeypatch)
    monkeypatch.setattr(sweep, "assert_sweep_fits", lambda grid_res: None, raising=True)
    _refuse_enqueue(monkeypatch, "execute_or_enqueue")

    with pytest.raises(HTTPException) as raised:
        asyncio.run(sweep.simulate_sweep(_Req(), user=USER, db=None))

    assert raised.value.status_code == 402
    assert "Trial simulation limit reached" in raised.value.detail

def test_a_sweep_that_exceeds_its_budget_reports_the_504_contract_rather_than_a_generic_500(monkeypatch):
    """This one is a proven defect, not a guard.

    sweep wraps its work in run_with_timeout, and that function raises an HTTPException 504 with a
    stated budget when the family runs long - the SL-22 contract, written so a caller learns the
    solve ran out of time instead of being killed by the platform. On master the route's catch-all
    caught that 504 and returned 500 "Internal simulation error.", so the one message that tells a
    person their sweep was too big was destroyed on the way out. The timeout is forced here by
    shrinking the family's budget rather than waiting a real minute.
    """
    from suspensionlab.backend.core import compute_timeout

    _patch_quota_to_pass(monkeypatch)
    monkeypatch.setattr(sweep, "assert_sweep_fits", lambda grid_res: None, raising=True)
    monkeypatch.setattr(
        compute_timeout,
        "contract_for",
        lambda family: compute_timeout.TimeoutContract(family=family, seconds=0.01),
        raising=True,
    )

    async def slow(**kwargs):
        await asyncio.sleep(0.5)

    monkeypatch.setattr(SimulationService, "execute_or_enqueue", staticmethod(slow), raising=True)

    with pytest.raises(HTTPException) as raised:
        asyncio.run(sweep.simulate_sweep(_Req(), user=USER, db=None))

    assert raised.value.status_code == 504
    assert "exceeded its" in raised.value.detail
