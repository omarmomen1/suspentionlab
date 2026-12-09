"""The handling route names the unsprung mass per axle, derives the sprung mass, and says what it assumed.

The page sent no unsprung mass at all, so the car was built from the dataclass defaults and the model
rescaled m_s, m_uf and m_ur by m / 1200. That rescale lives in physics/handling_model.py, which is a
frozen file, so the route now puts the sprung mass on the request itself and that path is never taken.
The re-certification that removes the rescale from the model is its own change.

Every test here goes through the route, which is the boundary the page and any API caller meet.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams
from suspensionlab.shared.models import HandlingParamsSchema, HandlingRequest

PAGE_CAR = {
    "m": 1320.0,
    "h_cg": 0.42,
    "tw_f": 1.62,
    "tw_r": 1.62,
    "K_wheel_f": 30000.0,
    "K_wheel_r": 30000.0,
    "K_arb_f": 20000.0,
    "K_arb_r": 10000.0,
    "C_l": 1.65,
    "C_d": 0.30,
    "frontal_area": 2.2,
}


def _diagram(body: dict) -> dict:
    req = handling_routes.HandlingDiagramRequest(**body)
    user = SimpleNamespace(user_id="user-test", plan="PRO", team_id=None, is_trial=False)
    return asyncio.run(handling_routes.get_handling_diagram(req, Response(), user=user, db=None))


def test_a_total_mass_is_split_with_the_stated_unsprung_mass_and_the_sprung_mass_takes_the_rest():
    p = handling_routes._build_params_obj(dict(PAGE_CAR))

    assert (p.m_uf, p.m_ur) == (100.0, 100.0)
    assert p.m_s == pytest.approx(1320.0 - 200.0)


def test_the_fs_ev_trial_figures_come_out_of_the_same_route():
    """m 275 with 37.5 kg per axle is the one unsprung figure with a source behind it."""
    p = handling_routes._build_params_obj({**PAGE_CAR, "m": 275.0, "m_uf": 37.5, "m_ur": 37.5})

    assert p.m_s == pytest.approx(200.0)
    assert (p.m_uf, p.m_ur) == (37.5, 37.5)


def test_the_unsprung_mass_does_not_move_when_the_cars_total_mass_moves():
    light = handling_routes._build_params_obj({**PAGE_CAR, "m": 900.0, "m_uf": 75.0, "m_ur": 75.0})
    heavy = handling_routes._build_params_obj({**PAGE_CAR, "m": 1600.0, "m_uf": 75.0, "m_ur": 75.0})

    assert (light.m_uf, light.m_ur) == (75.0, 75.0)
    assert (heavy.m_uf, heavy.m_ur) == (75.0, 75.0)
    assert light.m_s == pytest.approx(750.0)
    assert heavy.m_s == pytest.approx(1450.0)


def test_a_total_mass_that_cannot_carry_the_unsprung_mass_is_refused():
    with pytest.raises(HTTPException) as raised:
        handling_routes._build_params_obj({**PAGE_CAR, "m": 200.0, "m_uf": 100.0, "m_ur": 100.0})

    assert raised.value.status_code == 422
    assert "unsprung mass" in raised.value.detail
    assert "m_uf" in raised.value.detail and "m_ur" in raised.value.detail
    assert "per-axle unsprung masses" in raised.value.detail


def test_a_total_that_does_not_match_its_parts_is_refused_rather_than_reconciled():
    with pytest.raises(HTTPException) as raised:
        handling_routes._build_params_obj({**PAGE_CAR, "m": 1000.0, "m_s": 900.0})

    assert raised.value.status_code == 422
    assert "does not add up" in raised.value.detail
    assert "m_uf" in raised.value.detail and "m_ur" in raised.value.detail
    assert "m must equal m_s + m_uf + m_ur" in raised.value.detail


def test_a_sprung_mass_the_frozen_model_would_rescale_is_refused_by_name():
    """1075 - 75 lands exactly on the model's 1000 kg default, and the model then rescales it."""
    with pytest.raises(HTTPException) as raised:
        handling_routes._build_params_obj({**PAGE_CAR, "m": 1075.0, "m_uf": 37.5, "m_ur": 37.5})

    assert raised.value.status_code == 422
    assert "1000 kg default" in raised.value.detail


def test_a_diagram_request_without_unsprung_mass_says_which_figure_it_used():
    out = _diagram({"params": dict(PAGE_CAR)})
    notice = " ".join(out["assumptions_warnings"])

    assert "m_uf" in notice
    assert "per front axle assumed" in notice
    assert "100.0 kg" in notice
    assert "both front corners together" in notice


def test_a_diagram_request_that_carries_unsprung_mass_gets_no_such_notice():
    out = _diagram({"params": {**PAGE_CAR, "m_uf": 37.5, "m_ur": 37.5}})
    notice = " ".join(out["assumptions_warnings"])

    assert "m_uf" not in notice
    assert "m_ur" not in notice


def test_the_unsprung_mass_reaches_the_solve():
    heavy = compute_handling_diagram(
        HandlingParams(**PAGE_CAR, m_s=1020.0, m_uf=150.0, m_ur=150.0), speed_kph=100.0
    )
    light = compute_handling_diagram(
        HandlingParams(**PAGE_CAR, m_s=1270.0, m_uf=25.0, m_ur=25.0), speed_kph=100.0
    )

    assert heavy["kus_linear_deg_per_g"] != light["kus_linear_deg_per_g"]


def test_the_async_job_schema_keeps_a_per_axle_unsprung_mass(monkeypatch):
    seen: dict = {}

    async def fake_enqueue(**kwargs):
        seen.update(kwargs)
        return "job-test"

    monkeypatch.setattr(
        handling_routes.SimulationService, "enqueue_simulation", fake_enqueue, raising=True
    )
    user = SimpleNamespace(user_id="user-test", plan="PRO", team_id=None)
    asyncio.run(
        handling_routes.simulate_handling(
            payload=HandlingRequest(params={**PAGE_CAR, "m_uf": 37.5, "m_ur": 37.5}),
            user=user,
            db=None,
        )
    )

    assert seen["payload"]["params"]["m_uf"] == 37.5
    assert seen["payload"]["params"]["m_ur"] == 37.5


def test_the_schema_states_the_per_axle_basis():
    description = HandlingParamsSchema.model_fields["m_uf"].description or ""

    assert "AXLE" in description.upper()
    assert "corner" in description.lower()


def test_the_refusal_for_an_impossible_mass_reaches_the_caller_as_a_422_not_a_500():
    """The guard was right and the route swallowed it.

    m 150 with 100 kg per axle leaves no sprung mass, and _resolve_masses refuses it with a 422 that
    names the numbers. The diagram endpoint's broad `except Exception` turned that refusal into a 500
    reading "Handling diagram calculation failed.", so a caller could not tell an impossible car from
    a broken solver. The refusal has to reach the caller.
    """
    with pytest.raises(HTTPException) as raised:
        _diagram({"params": {**PAGE_CAR, "m": 150.0, "m_uf": 100.0, "m_ur": 100.0}})

    assert raised.value.status_code == 422
    assert "leaves no sprung mass" in raised.value.detail
    assert "200 kg of unsprung mass" in raised.value.detail


def test_provenance_names_a_kinematics_study_only_when_the_run_carried_one():
    """No study means no study. It does not mean a literal string that looks like one."""
    from suspensionlab.physics.handling_analysis import build_handling_provenance

    assert build_handling_provenance()["kinematics_study_id"] is None
    assert (
        build_handling_provenance(kinematics_study_id="KIN-2026-014")["kinematics_study_id"]
        == "KIN-2026-014"
    )
