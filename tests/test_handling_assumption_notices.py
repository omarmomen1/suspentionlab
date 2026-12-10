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
from suspensionlab.physics.handling_model import HandlingParams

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


def _compare(setup_a: dict, setup_b: dict, response: Response | None = None) -> dict:
    req = handling_routes.SetupComparisonRequest(setup_a=dict(setup_a), setup_b=dict(setup_b))
    return asyncio.run(
        handling_routes.compare_setups_endpoint(
            req=req, response=response or Response(), user=None, db=None
        )
    )


def _sweep(base: dict) -> dict:
    req = handling_routes.ParameterSweepRequest(
        base_params=dict(base), parameter_name="K_arb_f", min_val=15000.0, max_val=35000.0, steps=5
    )
    return asyncio.run(
        handling_routes.parameter_sweep_endpoint(req=req, response=Response(), user=None, db=None)
    )


# A second, differently sprung car, so a comparison has something to compare. The bar step is the one
# the affects lists were measured with.
STIFFER_BAR = {**BARE_CAR, "K_arb_f": 40000.0}


def test_the_diagram_payload_carries_the_notices_as_objects():
    out = _diagram({"params": dict(BARE_CAR)})

    notices = out["assumption_notices"]
    assert isinstance(notices, list) and notices
    for notice in notices:
        assert set(notice) == NOTICE_KEYS
        assert isinstance(notice["code"], str) and notice["code"].isupper()
        assert isinstance(notice["message"], str) and notice["message"]
        assert isinstance(notice["assumed_value"], float)
        assert isinstance(notice["unit"], str) and notice["unit"]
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


def test_the_compare_payload_carries_the_notices_as_objects():
    out = _compare(BARE_CAR, STIFFER_BAR)

    notices = out["assumption_notices"]
    assert isinstance(notices, list) and notices
    for notice in notices:
        assert set(notice) == NOTICE_KEYS
    assert [n["message"] for n in notices] == out["assumptions_warnings"]
    codes = [n["code"] for n in notices]
    # One notice per axle, named by the model's own keys rather than counted: the axles are what the
    # route iterates over, so a third axle would join this test instead of silently escaping it.
    for wheel_key in handling_routes._WHEEL_RATE_ALIASES:
        assert any(wheel_key in message for message in out["assumptions_warnings"]), wheel_key
    for unsprung_key in (f for f in HandlingParams.__dataclass_fields__ if f.startswith("m_u")):
        assert any(unsprung_key in message for message in out["assumptions_warnings"]), unsprung_key
    # Both setups were bare, so the same assumption must be said once rather than twice.
    assert len(codes) == len(set(zip(codes, out["assumptions_warnings"])))


def test_a_compare_of_two_cars_that_supply_their_rates_gets_no_notices():
    out = _compare(FULL_CAR, {**FULL_CAR, "K_arb_f": 40000.0})

    assert out["assumption_notices"] == []
    assert out["assumptions_warnings"] == []


def test_the_compare_cache_hit_still_carries_the_notices():
    # A distinct car so the hit is this test's own entry, not another test's payload.
    car = {**BARE_CAR, "m": 1180.0}
    first = _compare(car, {**car, "K_arb_f": 40000.0})
    second_response = Response()
    second = _compare(car, {**car, "K_arb_f": 40000.0}, response=second_response)

    assert second_response.headers["X-Cache"] == "hit"
    assert second["assumption_notices"] == first["assumption_notices"]
    assert second["assumption_notices"], "a cached comparison must not lose its disclosure"


def test_the_sweep_payload_carries_the_notices_as_objects():
    out = _sweep(BARE_CAR)

    notices = out["assumption_notices"]
    assert [n["message"] for n in notices] == out["assumptions_warnings"]
    for notice in notices:
        assert set(notice) == NOTICE_KEYS
    assert {n["code"] for n in notices} == {"WHEEL_RATE_ASSUMED", "UNSPRUNG_MASS_ASSUMED"}


def test_a_sweep_of_a_car_that_supplies_its_rates_gets_no_notices():
    out = _sweep(FULL_CAR)

    assert out["assumption_notices"] == []
    assert out["assumptions_warnings"] == []


def test_the_affects_lists_name_fields_the_compare_and_sweep_responses_have():
    comparison = _compare(BARE_CAR, STIFFER_BAR)
    for notice in comparison["assumption_notices"]:
        for field in notice["affects"]:
            assert field in comparison, field

    swept = _sweep(BARE_CAR)
    for notice in swept["assumption_notices"]:
        for field in notice["affects"]:
            assert field in swept, field


def test_an_ignored_field_is_reported_by_compare_and_sweep_too():
    # `spring_rate_f` is not a HandlingParams field and not one of the seat-rate keys, so the model
    # never sees it. It used to vanish without a word on every route.
    noisy = {**BARE_CAR, "spring_rate_f": 28000.0}

    comparison = _compare(noisy, {**noisy, "K_arb_f": 40000.0})
    swept = _sweep(noisy)

    for payload in (comparison, swept):
        ignored = [n for n in payload["assumption_notices"] if n["code"] == "IGNORED_INPUT"]
        assert ignored, payload["assumption_notices"]
        assert "spring_rate_f" in ignored[0]["message"]
