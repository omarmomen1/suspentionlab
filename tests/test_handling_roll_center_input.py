"""Roll centre heights come from the kinematics table, and a request that carries rc_f or rc_r is refused.

Until this branch the route answered 200, discarded the values, and suppressed the notice that would
have admitted the fallback, because the notice's condition read the raw request rather than the car
that was built. These tests go through the routes, which is the boundary a client meets.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException, Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes

PAGE_CAR = {
    "m": 1320.0,
    "m_uf": 37.5,
    "m_ur": 37.5,
    "h_cg": 0.42,
    "K_wheel_f": 45000.0,
    "K_wheel_r": 52000.0,
    "K_arb_f": 20000.0,
    "K_arb_r": 10000.0,
    "tw_f": 1.62,
    "tw_r": 1.62,
    "C_l": 1.65,
    "C_d": 0.30,
    "frontal_area": 2.2,
}

#: A kinematics table the route can build a SuspensionLUT from: the frozen model's own key names.
KINEMATICS_LUT = {
    "heave_z": [-0.05, 0.0, 0.05],
    "camber": [-0.070, -0.035, 0.0],
    "toe": [0.0, 0.0, 0.0],
    "rc_z": [0.040, 0.050, 0.060],
}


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


@pytest.mark.parametrize("extra", [{"rc_f": 0.10}, {"rc_r": 0.12}, {"rc_f": 0.10, "rc_r": 0.12}])
def test_the_diagram_refuses_a_roll_centre_height_by_name(extra):
    with pytest.raises(HTTPException) as raised:
        _diagram({"params": {**PAGE_CAR, **extra}})

    detail = raised.value.detail
    assert raised.value.status_code == 422
    for key in extra:
        assert key in detail
    assert "not a handling-model parameter" in detail or "not handling-model parameters" in detail
    assert "kinematics_lut_f" in detail and "kinematics_study_id" in detail


def test_the_refusal_says_it_is_a_change_and_why_it_is_the_honest_one():
    with pytest.raises(HTTPException) as raised:
        _diagram({"params": {**PAGE_CAR, "rc_f": 0.10}})

    detail = raised.value.detail
    assert "answered 200 and discarded what it was given" in detail
    assert "Nothing internal and no page sends these fields" in detail
    assert "0.05 m front / 0.06 m rear fallback" in detail


def test_every_params_dict_endpoint_refuses_it_because_they_build_the_car_the_same_way():
    for pdump in ({**PAGE_CAR, "rc_f": 0.10}, {**PAGE_CAR, "rc_r": 0.12}):
        with pytest.raises(HTTPException) as raised:
            handling_routes._build_params_obj(dict(pdump))
        assert raised.value.status_code == 422


def test_the_scenario_endpoint_refuses_it_too():
    with pytest.raises(HTTPException) as raised:
        _scenario({"params": {**PAGE_CAR, "rc_f": 0.10}})

    assert raised.value.status_code == 422
    assert "rc_f" in raised.value.detail


def test_the_roll_centre_notice_fires_on_the_table_alone():
    out = _diagram({"params": dict(PAGE_CAR)})
    notices = [n for n in out["assumption_notices"] if n["code"] == "ROLL_CENTER_DEFAULTED"]

    assert len(notices) == 1
    assert "without a K&C LUT" in notices[0]["message"]


def test_a_car_with_both_tables_gets_no_roll_centre_notice():
    out = _diagram(
        {"params": {**PAGE_CAR, "kinematics_lut_f": KINEMATICS_LUT, "kinematics_lut_r": KINEMATICS_LUT}}
    )
    codes = [n["code"] for n in out["assumption_notices"]]

    assert "ROLL_CENTER_DEFAULTED" not in codes
    # This car carries both tables but no tyre coefficients and no steer compliance, so the response
    # says which tyre set produced the diagram and that the compliance term is assumed. Those are the
    # only notices it is allowed: nothing about the roll centre.
    assert codes == ["TYRE_SET_ASSUMED", "STEER_COMPLIANCE_ASSUMED"]


def test_one_table_missing_still_says_the_heights_defaulted_and_which_axle():
    out = _diagram({"params": {**PAGE_CAR, "kinematics_lut_f": KINEMATICS_LUT}})
    notices = [n for n in out["assumption_notices"] if n["code"] == "ROLL_CENTER_DEFAULTED"]

    assert len(notices) == 1
    # A caller that sent a table is not told it sent none.
    assert "Only the front table was supplied" in notices[0]["message"]
    assert "rear height above is the fallback" in notices[0]["message"]


def test_the_other_axle_is_named_when_only_the_rear_table_is_supplied():
    out = _diagram({"params": {**PAGE_CAR, "kinematics_lut_r": KINEMATICS_LUT}})
    notices = [n for n in out["assumption_notices"] if n["code"] == "ROLL_CENTER_DEFAULTED"]

    assert "Only the rear table was supplied" in notices[0]["message"]
    assert "front height above is the fallback" in notices[0]["message"]


def test_a_key_the_model_has_no_parameter_for_is_reported_rather_than_dropped():
    out = _diagram({"params": {**PAGE_CAR, "camber_gain_per_mm": 0.4}})
    ignored = [n for n in out["assumption_notices"] if n["code"] == "IGNORED_INPUT"]

    assert len(ignored) == 1
    assert "camber_gain_per_mm" in ignored[0]["message"]
    assert ignored[0]["assumed_value"] is None
    assert ignored[0]["unit"] == ""
    assert ignored[0]["affects"] == []
    # The solve still answers, and the sentence list is untouched: this is a report, not a refusal.
    assert out["diagram"]["kus_linear_deg_per_g"] is not None
    assert all("camber_gain_per_mm" not in warning for warning in out["assumptions_warnings"])


def test_the_ignored_notice_comes_after_the_assumption_notices():
    out = _diagram({"params": {**PAGE_CAR, "camber_gain_per_mm": 0.4}})
    codes = [n["code"] for n in out["assumption_notices"]]

    assert codes[-1] == "IGNORED_INPUT"
    assert out["assumptions_warnings"] == [
        n["message"] for n in out["assumption_notices"] if n["code"] != "IGNORED_INPUT"
    ]


def test_the_keys_the_route_consumes_itself_are_not_called_ignored():
    # The seat rates and their motion ratios are how a car arrives without wheel rates: the route
    # derives K_wheel from them, so they are consumed, not ignored.
    seat_car = {key: value for key, value in PAGE_CAR.items() if not key.startswith("K_wheel")}
    seat_car.update(
        {
            "spring_seat_rate_f": 85000.0,
            "spring_seat_rate_r": 95000.0,
            "MR_f": 0.62,
            "MR_r": 0.58,
        }
    )
    out = _diagram({"params": seat_car})
    codes = [n["code"] for n in out["assumption_notices"]]

    assert "IGNORED_INPUT" not in codes


def test_the_scenario_reports_an_ignored_key_too():
    out = _scenario({"params": {**PAGE_CAR, "camber_gain_per_mm": 0.4}})
    ignored = [n for n in out["assumption_notices"] if n["code"] == "IGNORED_INPUT"]

    assert len(ignored) == 1
    assert "camber_gain_per_mm" in ignored[0]["message"]


def test_no_other_key_can_suppress_the_roll_centre_notice():
    out = _diagram({"params": {**PAGE_CAR, "camber_gain_per_mm": 0.4}})
    codes = [n["code"] for n in out["assumption_notices"]]

    assert "ROLL_CENTER_DEFAULTED" in codes
