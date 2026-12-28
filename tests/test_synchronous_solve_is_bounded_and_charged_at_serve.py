"""A synchronous solve must answer inside the proxy hop, and cost nothing when it does not.

/simulate/full-car held the response until the solve finished, bounded itself at 45 seconds, and
metered the run before the solve. The studio's rewrite hop gives up at 30 seconds and answers
500 text/plain, so a heavy input was cut at the proxy, the backend kept computing, and the user
had paid a run for an answer they never received. half-car's bound was exactly 30.0, which is a
coin toss rather than a guarantee.

Two properties, both tested here: the bound is a number the route can answer within, and the
charge happens only once the answer exists.
"""
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes.simulate import full_car, half_car
from suspensionlab.backend.core import compute_governance


def test_the_synchronous_bound_is_below_the_proxy_hop():
    # The hop answers 500 at its own limit. A bound at or above it can never be reached.
    assert compute_governance.SYNC_SOLVE_DEADLINE_S < compute_governance.PROXY_HOP_DEADLINE_S


def test_the_timeout_sentence_says_the_input_is_too_heavy_rather_than_that_it_timed_out():
    sentence = compute_governance.SYNC_SOLVE_TOO_HEAVY
    assert "too heavy" in sentence.lower()
    # It has to tell the reader what to do next, not just that something went wrong, and only
    # things the product can actually do: there is no queued full-car route to point at.
    assert "step profile" in sentence.lower()
    assert "queued route" not in sentence.lower()


def _user():
    return SimpleNamespace(user_id=str(uuid.uuid4()), plan="PRO", is_trial=False)


class _FakeDb:
    async def execute(self, *args, **kwargs):
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalar_one=lambda: 0)


def _patch_common(monkeypatch, outcome):
    """Patch the metering and the solver, and record what the route charged.

    The physics types need their whole parameter set, so they are stubbed: this test is about
    when the route charges and what it does when the solve does not finish, not about the model.
    """
    charged = []

    class _StubParams:
        def __init__(self, **kwargs):
            self.speed_mps = 30.0
            self.L = 2.6

    class _StubProfile:
        def __init__(self, **kwargs):
            pass

    def _fake_road_fn(profile):
        import numpy as np

        return (lambda t: np.zeros_like(np.asarray(t, dtype=float))), None

    monkeypatch.setattr(full_car, "FullCarParams", _StubParams)
    monkeypatch.setattr(full_car, "FourCornerRoadProfile", _StubProfile)
    monkeypatch.setattr(full_car, "_road_profile_fn", _fake_road_fn)
    monkeypatch.setattr(full_car, "full_car_arb_from_wheel_rates", lambda d: {})
    monkeypatch.setattr(half_car, "HalfCarParams", _StubParams)

    async def fake_concurrency(*a, **k):
        return None

    async def fake_quota(*a, **k):
        return None

    async def fake_record(db, user_id):
        charged.append(user_id)

    async def fake_bounded(*a, **k):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(full_car, "assert_user_concurrency", fake_concurrency)
    monkeypatch.setattr(full_car, "assert_simulation_quota", fake_quota)
    monkeypatch.setattr(full_car, "record_simulation_usage", fake_record)
    monkeypatch.setattr(full_car, "bounded_run", fake_bounded)
    monkeypatch.setattr(half_car, "assert_user_concurrency", fake_concurrency)
    monkeypatch.setattr(half_car, "assert_simulation_quota", fake_quota)
    monkeypatch.setattr(half_car, "record_simulation_usage", fake_record)
    monkeypatch.setattr(half_car, "bounded_run", fake_bounded)
    return charged


@pytest.mark.asyncio
async def test_a_full_car_solve_that_runs_out_of_time_charges_nothing(monkeypatch):
    charged = _patch_common(monkeypatch, TimeoutError())
    payload = SimpleNamespace(params=SimpleNamespace(model_dump=lambda: {}), profile=SimpleNamespace(model_dump=lambda: {}))

    with pytest.raises(HTTPException) as refused:
        await full_car.simulate_full_car(payload=payload, user=_user(), db=_FakeDb())

    assert refused.value.status_code == 504
    assert "too heavy" in str(refused.value.detail).lower()
    assert charged == [], "a solve that never answered was charged"


@pytest.mark.asyncio
async def test_the_timeout_the_solver_actually_raises_is_the_one_the_route_catches(monkeypatch):
    # bounded_run re-raises asyncio.TimeoutError, which is not the builtin TimeoutError on this
    # interpreter. Catching only the builtin sent a real timeout to the generic handler, so a
    # solve that ran out of time was reported as bad parameters.
    import asyncio

    charged = _patch_common(monkeypatch, asyncio.TimeoutError())
    payload = SimpleNamespace(params=SimpleNamespace(model_dump=lambda: {}), profile=SimpleNamespace(model_dump=lambda: {}))

    with pytest.raises(HTTPException) as refused:
        await full_car.simulate_full_car(payload=payload, user=_user(), db=_FakeDb())

    assert refused.value.status_code == 504
    assert "too heavy" in str(refused.value.detail).lower()
    assert charged == []


@pytest.mark.asyncio
async def test_a_half_car_solve_that_runs_out_of_time_charges_nothing(monkeypatch):
    charged = _patch_common(monkeypatch, TimeoutError())
    payload = SimpleNamespace(params=SimpleNamespace(model_dump=lambda: {}), profile=SimpleNamespace(model_dump=lambda: {}))

    with pytest.raises(HTTPException) as refused:
        await half_car.simulate_half_car(payload=payload, user=_user(), db=_FakeDb())

    assert refused.value.status_code == 504
    assert charged == [], "a solve that never answered was charged"


@pytest.mark.asyncio
async def test_a_spent_quota_refuses_before_any_solver_time(monkeypatch):
    solved = []

    async def fake_concurrency(*a, **k):
        return None

    async def refusing_quota(*a, **k):
        raise HTTPException(status_code=402, detail="Monthly simulation quota reached.")

    async def fake_bounded(*a, **k):
        solved.append(1)
        return {}

    monkeypatch.setattr(full_car, "assert_user_concurrency", fake_concurrency)
    monkeypatch.setattr(full_car, "assert_simulation_quota", refusing_quota)
    monkeypatch.setattr(full_car, "bounded_run", fake_bounded)

    payload = SimpleNamespace(params=SimpleNamespace(model_dump=lambda: {}), profile=SimpleNamespace(model_dump=lambda: {}))
    with pytest.raises(HTTPException) as refused:
        await full_car.simulate_full_car(payload=payload, user=_user(), db=_FakeDb())

    assert refused.value.status_code == 402
    assert solved == [], "the solver ran for a request the quota had already refused"
