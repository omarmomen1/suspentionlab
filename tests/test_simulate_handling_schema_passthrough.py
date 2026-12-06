"""A caller-supplied setup must reach the handling job, not be dropped by the request schema.

``HandlingRequest.params`` used a schema that listed only mass, yaw inertia, CG height, roll
distribution and the tyre coefficients, and pydantic ignores unknown fields, so springs, ARBs,
dampers, track widths and aero terms posted to ``/simulate/handling`` were silently discarded and
the job ran on the dataclass defaults.  These tests post through the route, capture what it
enqueues, and build the ``HandlingParams`` the worker builds.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams
from suspensionlab.shared.models import HandlingRequest

STIFF_SETUP = {
    "m": 1200.0,
    "h_cg": 0.42,
    "K_spring_f": 45000.0,
    "K_spring_r": 52000.0,
    "K_arb_f": 35000.0,
    "K_arb_r": 25000.0,
    "tw_f": 1.58,
    "tw_r": 1.56,
    "C_damper_f": 4200.0,
    "C_damper_r": 3900.0,
    "C_l": 0.9,
    "C_d": 0.31,
    "frontal_area": 2.1,
}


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


def _post(body: dict) -> None:
    user = SimpleNamespace(user_id="user-test", plan="PRO", team_id=None)
    asyncio.run(
        handling_routes.simulate_handling(
            payload=HandlingRequest(**body), user=user, db=None
        )
    )


def _worker_params(payload: dict) -> HandlingParams:
    pdump = payload["params"].copy()
    valid = HandlingParams.__dataclass_fields__.keys()
    return HandlingParams(**{k: v for k, v in pdump.items() if k in valid and v is not None})


def test_setup_fields_reach_the_worker(enqueued):
    _post({"params": dict(STIFF_SETUP)})

    sent = enqueued["payload"]["params"]
    # The schema field is K_wheel_f now; a client that still sends K_spring_f is accepted
    # through the alias and lands on the same field.
    renamed = {"K_spring_f": "K_wheel_f", "K_spring_r": "K_wheel_r"}
    for key, value in STIFF_SETUP.items():
        sent_key = renamed.get(key, key)
        assert sent_key in sent, f"{key} was dropped by the request schema"
        assert sent[sent_key] == pytest.approx(value), key

    p = _worker_params(enqueued["payload"])
    assert p.K_wheel_f == pytest.approx(45000.0)
    assert p.K_wheel_r == pytest.approx(52000.0)
    assert p.K_arb_f == pytest.approx(35000.0)
    assert p.K_arb_r == pytest.approx(25000.0)
    assert p.C_damper_f == pytest.approx(4200.0)
    assert p.C_damper_r == pytest.approx(3900.0)
    assert p.tw_f == pytest.approx(1.58)
    assert p.tw_r == pytest.approx(1.56)
    assert p.frontal_area == pytest.approx(2.1)


def test_the_computed_output_reflects_the_posted_setup(enqueued):
    _post({"params": dict(STIFF_SETUP)})
    posted = compute_handling_diagram(
        _worker_params(enqueued["payload"]), speed_kph=100.0, max_ay_g=0.6, n_points=8
    )

    _post({"params": {"m": 1200.0, "h_cg": 0.42}})
    defaults = compute_handling_diagram(
        _worker_params(enqueued["payload"]), speed_kph=100.0, max_ay_g=0.6, n_points=8
    )

    posted_pct = posted["load_transfer_summary"]["front_roll_stiffness_pct"]
    default_pct = defaults["load_transfer_summary"]["front_roll_stiffness_pct"]
    assert posted_pct != pytest.approx(default_pct), (posted_pct, default_pct)
