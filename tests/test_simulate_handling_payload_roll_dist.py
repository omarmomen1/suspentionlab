"""The /simulate/handling payload must not invent a roll_dist the caller never sent.

``HandlingRequest.params`` is a schema whose ``roll_dist`` defaults to 0.55, and the route used to
dump it with ``model_dump()``, so every request carried a roll_dist even when the caller left it out
and the derived front fraction from the car's own springs was never used.  These tests go through
the route itself: they post a request, capture the payload the route enqueues, and build the
``HandlingParams`` the worker would build from it.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_model import HandlingParams, effective_roll_dist
from suspensionlab.shared.models import HandlingRequest


@pytest.fixture
def enqueued(monkeypatch):
    seen = {}

    async def fake_enqueue(**kwargs):
        seen.update(kwargs)
        return "job-test"

    monkeypatch.setattr(
        handling_routes.SimulationService, "enqueue_simulation", fake_enqueue, raising=True
    )
    return seen


def _post(body: dict) -> dict:
    user = SimpleNamespace(user_id="user-test", plan="PRO", team_id=None)
    asyncio.run(
        handling_routes.simulate_handling(
            payload=HandlingRequest(**body), user=user, db=None
        )
    )
    return body


def _worker_params(payload: dict) -> HandlingParams:
    """What the worker builds from the enqueued payload."""
    pdump = payload["params"].copy()
    valid = HandlingParams.__dataclass_fields__.keys()
    return HandlingParams(**{k: v for k, v in pdump.items() if k in valid and v is not None})


def _derived_roll_dist(p: HandlingParams) -> float:
    k_roll_f = 0.5 * p.K_spring_f * (p.tw_f ** 2) + p.K_arb_f
    k_roll_r = 0.5 * p.K_spring_r * (p.tw_r ** 2) + p.K_arb_r
    return k_roll_f / (k_roll_f + k_roll_r)


def test_request_without_roll_dist_derives_it_from_the_springs(enqueued):
    _post({"params": {"m": 1200.0, "K_arb_f": 35000.0, "K_spring_f": 45000.0}})

    assert "roll_dist" not in enqueued["payload"]["params"], (
        "the route materialised a roll_dist the caller never sent"
    )
    p = _worker_params(enqueued["payload"])
    derived = _derived_roll_dist(p)
    assert effective_roll_dist(p) == pytest.approx(derived, abs=1e-12)
    assert effective_roll_dist(p) != pytest.approx(0.55, abs=1e-6)


def test_request_with_an_explicit_roll_dist_is_honoured(enqueued):
    _post({"params": {"m": 1200.0, "K_arb_f": 35000.0, "K_spring_f": 45000.0, "roll_dist": 0.64}})

    assert enqueued["payload"]["params"]["roll_dist"] == pytest.approx(0.64)
    p = _worker_params(enqueued["payload"])
    assert effective_roll_dist(p) == pytest.approx(0.64, abs=1e-9)
