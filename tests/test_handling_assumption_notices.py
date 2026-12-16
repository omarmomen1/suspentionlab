"""The handling responses carry their assumptions twice: the sentences as before, and the objects a page renders.

`assumptions_warnings` is the list of sentences these routes have always returned, and something else
may read it, so it stays. `assumption_notices` is the same assumptions as objects with a stable code,
the sentence, the figure, its unit and the response fields it moves. Both come from one list in the
route, so a page cannot render a different set from the one the sentences describe.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_diagram_bounded import _FALLBACK_ROLL_CENTER_M

# The page's car, with no unsprung mass and no wheel rate: every notice fires.
#: The frozen model's own kinematics key names; the route builds a SuspensionLUT from these.
KINEMATICS_LUT = {
    "heave_z": [-0.05, 0.0, 0.05],
    "camber": [-0.070, -0.035, 0.0],
    "toe": [0.0, 0.0, 0.0],
    "rc_z": [0.040, 0.050, 0.060],
}
BARE_CAR = {
    "m": 1320.0,
    "h_cg": 0.42,
    "tw_f": 1.62,
    "tw_r": 1.62,
    "K_arb_f": 20000.0,
    "K_arb_r": 10000.0,
    "C_l": 1.65,
    "C_d": 0.30,
    "frontal_area": 2.2,
}
FULL_CAR = {
    **BARE_CAR,
    "m_uf": 37.5,
    "m_ur": 37.5,
    "K_wheel_f": 45000.0,
    "K_wheel_r": 52000.0,
    # A car is complete when it carries the tables the heights come from, not when it carries rc_f and
    # rc_r: the route refuses those by name, and before this branch it accepted them and threw them away.
    "kinematics_lut_f": dict(KINEMATICS_LUT),
    "kinematics_lut_r": dict(KINEMATICS_LUT),
    # A complete car also says which tyre set it runs. Without this the model's generic set is used and
    # the response now says so, which is the point of TYRE_SET_ASSUMED.
    "tire_coeffs": {"pDy1": 1.02, "pKy1": 14.0},
    # And it says what its structure does under load: steer compliance is measurable only on a K&C
    # rig, so a car that carries one is a car that measured it. 0.06 deg/kN here, inside the
    # published 0.02 to 0.08 range, so the notice is silenced by data rather than by a default.
    "steer_compliance_deg_per_kn": 0.06,
}
NOTICE_KEYS = {"code", "message", "assumed_value", "unit", "affects", "assumed_values"}


def _diagram(body: dict) -> dict:
    req = handling_routes.HandlingDiagramRequest(**body)
    return asyncio.run(
        handling_routes.get_handling_diagram(req=req, response=Response(), user=None, db=None)
    )


def _scenario(body: dict) -> dict:
    req = handling_routes.HandlingScenarioRequest(**body)
    return asyncio.run(
        handling_routes.run_handling_scenario(req=req, response=Response(), user=None, db=None)
    )


def test_the_diagram_payload_carries_the_notices_as_objects():
    out = _diagram({"params": dict(BARE_CAR)})

    notices = out["assumption_notices"]
    assert isinstance(notices, list) and notices
    for notice in notices:
        assert set(notice) == NOTICE_KEYS
        assert isinstance(notice["code"], str) and notice["code"].isupper()
        assert isinstance(notice["message"], str) and notice["message"]
        # A notice that reports a whole set rather than one figure carries null and an empty unit; the
        # schema documents that, and the tyre notice is the case that uses it.
        assert notice["assumed_value"] is None or isinstance(notice["assumed_value"], float)
        assert isinstance(notice["unit"], str)
        if notice["assumed_value"] is not None:
            assert notice["unit"]
        assert isinstance(notice["affects"], list)
        assert all(isinstance(field, str) for field in notice["affects"])


def test_the_two_fields_are_the_same_assumptions_in_the_same_order():
    out = _diagram({"params": dict(BARE_CAR)})

    assert [n["message"] for n in out["assumption_notices"]] == out["assumptions_warnings"]


def test_the_wheel_rate_notice_carries_the_figure_unit_and_what_it_moves():
    out = _diagram({"params": dict(BARE_CAR)})
    front = next(
        n for n in out["assumption_notices"]
        if n["code"] == "WHEEL_RATE_ASSUMED" and "K_wheel_f" in n["message"]
    )

    assert front["assumed_value"] == pytest.approx(
        handling_routes.WHEEL_RATE_DEFAULTS_N_PER_M["K_wheel_f"]
    )
    assert front["unit"] == "N/m"
    assert front["affects"] == ["kus_linear_deg_per_g", "load_transfer_summary", "points"]


def test_the_unsprung_notice_carries_the_figure_and_the_axle_basis():
    out = _diagram({"params": dict(BARE_CAR)})
    front = next(
        n for n in out["assumption_notices"]
        if n["code"] == "UNSPRUNG_MASS_ASSUMED" and "m_uf" in n["message"]
    )

    assert front["assumed_value"] == pytest.approx(handling_routes.UNSPRUNG_DEFAULT_KG_PER_AXLE)
    assert front["unit"] == "kg"
    assert "kus_linear_deg_per_g" in front["affects"]


def test_the_roll_center_notice_carries_both_heights():
    out = _diagram({"params": dict(BARE_CAR)})
    notice = next(n for n in out["assumption_notices"] if n["code"] == "ROLL_CENTER_DEFAULTED")

    assert notice["unit"] == "m"
    assert notice["assumed_values"] == {
        "front": pytest.approx(_FALLBACK_ROLL_CENTER_M["front"]),
        "rear": pytest.approx(_FALLBACK_ROLL_CENTER_M["rear"]),
    }
    assert notice["affects"] == ["roll_center_heights_m"]


def test_a_car_that_carries_everything_gets_no_notices_and_no_sentences():
    out = _diagram({"params": dict(FULL_CAR)})

    assert out["assumption_notices"] == []
    assert out["assumptions_warnings"] == []


def test_the_scenario_payload_carries_the_notices_as_objects_too():
    out = _scenario({"params": dict(BARE_CAR)})

    notices = out["assumption_notices"]
    assert [n["message"] for n in notices] == out["assumptions_warnings"]
    wheel = next(n for n in notices if n["code"] == "WHEEL_RATE_ASSUMED")
    assert wheel["affects"] == ["metrics", "time_series", "validity"]


def test_the_affects_lists_name_fields_the_response_actually_has():
    diagram = _diagram({"params": dict(BARE_CAR)})
    for notice in diagram["assumption_notices"]:
        for field in notice["affects"]:
            assert field in diagram["diagram"], field

    scenario = _scenario({"params": dict(BARE_CAR)})
    for notice in scenario["assumption_notices"]:
        for field in notice["affects"]:
            assert field in scenario, field


def test_the_notice_schema_is_on_the_route_so_the_next_reader_sees_the_shape():
    fields = handling_routes.AssumptionNotice.model_fields

    assert {"code", "message", "assumed_value", "unit", "affects"} <= set(fields)
    assert all(fields[name].description for name in ("code", "message", "assumed_value", "unit", "affects"))


def test_a_request_without_tyre_coefficients_says_which_set_produced_the_gradient():
    """The gap this closes: the unsprung mass was disclosed and the tyre set behind the gradient was not."""
    out = _diagram({"params": dict(BARE_CAR)})
    notice = next(n for n in out["assumption_notices"] if n["code"] == handling_routes.TYRE_SET_ASSUMED_CODE)

    assert "Magic Formula" in notice["message"]
    assert "not a measurement" in notice["message"]
    assert "understeer gradient" in notice["message"]
    # No single figure is named, because the assumption is a whole coefficient set.
    assert notice["assumed_value"] is None
    assert notice["unit"] == ""
    # The fields the default set actually moves, measured by solving the car twice with different sets.
    assert notice["affects"] == ["ay_peak_g", "kus_linear_deg_per_g", "points", "tire_envelopes"]
    assert notice["message"] in out["assumptions_warnings"]


def test_supplying_tyre_coefficients_silences_the_tyre_notice():
    out = _diagram({"params": {**BARE_CAR, "tire_coeffs": {"pDy1": 1.02, "pKy1": 14.0}}})

    codes = [n["code"] for n in out["assumption_notices"]]
    assert handling_routes.TYRE_SET_ASSUMED_CODE not in codes
    assert not any("Magic Formula" in sentence for sentence in out["assumptions_warnings"])


def test_the_scenario_payload_carries_the_tyre_notice_too():
    out = _scenario({"params": dict(BARE_CAR)})
    notice = next(n for n in out["assumption_notices"] if n["code"] == handling_routes.TYRE_SET_ASSUMED_CODE)

    # Measured the same way: the step-steer scenario moves in metrics and time_series, not in validity.
    assert notice["affects"] == ["metrics", "time_series"]
