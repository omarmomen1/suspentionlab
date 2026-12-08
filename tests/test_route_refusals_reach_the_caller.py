"""A refusal the route already makes has to reach the caller as itself.

Every route here refuses something and states why: an expired trial, a spent quota, an impossible
car. Each refusal is an HTTPException with a status and a sentence. What used to happen is that a
catch-all further out caught it and replaced it with a 500 and a generic message, so the user read
"Failed creating question" or "Internal simulation error" instead of the limit they had hit. One of
those makes them retry; the other makes them buy.

These tests call the endpoints with the refusal forced and assert the same HTTPException comes back
out. They fail on master because the catch-all turns it into a 500.

quarter_car and sweep carry the same guard and are not exercised here: reaching their refusal needs a
database session that does real work first. The lint rule that follows this change covers every route
module, including those two.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import correlation_routes, question_routes
from suspensionlab.backend.api.routes.simulate import active, monte_carlo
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


class _Req:
    """Stands in for any of the simulate request models: the route only calls model_dump()."""

    def model_dump(self, *args, **kwargs):
        return {}


@pytest.mark.parametrize(
    "endpoint",
    [active.simulate_active, monte_carlo.simulate_monte_carlo],
)
def test_the_guard_is_in_place_so_a_future_refusal_from_the_enqueue_path_is_not_flattened(
    monkeypatch, endpoint
):
    """Defensive, not a proven defect.

    SimulationService.enqueue_simulation raises nothing today - no HTTPException and no exception of
    its own - so this route's try body cannot refuse at the moment. The guard is still the right
    shape: the day the service refuses, or a caller error is raised inside that call, the catch-all
    would otherwise turn it into 500 "Internal simulation error." This test proves the guard, not a
    refusal the code currently produces. Contrast the three entitlement tests above, where
    assert_trial_access really does raise a 403 and the 500 really did eat it.
    """
    from suspensionlab.backend.services.simulation_service import SimulationService

    async def refuse(**kwargs):
        raise _quota()

    monkeypatch.setattr(SimulationService, "enqueue_simulation", staticmethod(refuse), raising=True)

    with pytest.raises(HTTPException) as raised:
        try:
            coro = endpoint(_Req(), response=SimpleNamespace(headers={}), user=USER, db=None)
        except TypeError:
            coro = endpoint(_Req(), user=USER, db=None)
        asyncio.run(coro)

    # Whichever refusal arrives first - a quota from the enqueue once the service refuses, or the auth
    # check the route runs before it - it has to arrive as itself rather than as a generic 500.
    assert raised.value.status_code != 500
    assert "Internal simulation error" not in str(raised.value.detail)
