"""The handling route says which wheel rate it assumed, the way it already says which unsprung mass it assumed.

The response named the assumed unsprung mass and the derived sprung mass and gave the spring rate no
note at all, so a caller reading the roll stiffness could not tell that 30000 N/m at the wheel was
the model's default rather than anything about their car. Every test here goes through the route,
which is the boundary the page and any API caller meet.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_model import HandlingParams

# The page's car, with the wheel rates left out: that is the request whose answer assumed them.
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
RATED_CAR = {**BARE_CAR, "K_wheel_f": 45000.0, "K_wheel_r": 52000.0}
SEAT_CAR = {
    **BARE_CAR,
    "spring_seat_rate_f": 85000.0,
    "spring_seat_rate_r": 95000.0,
    "MR_f": 0.62,
    "MR_r": 0.58,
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


def _rate_notices(out: dict) -> str:
    return " ".join(n for n in out["assumptions_warnings"] if "Wheel rate" in n)


def test_a_diagram_request_without_a_wheel_rate_says_which_figure_it_used():
    notice = _rate_notices(_diagram({"params": dict(BARE_CAR)}))

    assert "K_wheel_f" in notice and "K_wheel_r" in notice
    assert "30000.0 N/m" in notice
    assert "at the front wheel assumed" in notice
    assert "at the rear wheel assumed" in notice
    assert "understeer gradient and load transfer in this response" in notice


def test_the_notice_names_the_rate_the_model_actually_runs():
    """The figure in the notice is the model's own default, read off the dataclass, not a retyped one."""
    p = handling_routes._build_params_obj(dict(BARE_CAR))
    notice = _rate_notices(_diagram({"params": dict(BARE_CAR)}))

    assert p.K_wheel_f == handling_routes.WHEEL_RATE_DEFAULTS_N_PER_M["K_wheel_f"]
    assert p.K_wheel_r == handling_routes.WHEEL_RATE_DEFAULTS_N_PER_M["K_wheel_r"]
    assert f"{p.K_wheel_f:.1f} N/m" in notice


def test_a_request_that_carries_both_wheel_rates_gets_no_such_notice():
    out = _diagram({"params": dict(RATED_CAR)})

    assert _rate_notices(out) == ""
    assert handling_routes._build_params_obj(dict(RATED_CAR)).K_wheel_f == pytest.approx(45000.0)


def test_seat_rates_with_motion_ratios_are_a_derived_rate_not_an_assumed_one():
    out = _diagram({"params": dict(SEAT_CAR)})
    p = handling_routes._build_params_obj(dict(SEAT_CAR))

    assert _rate_notices(out) == ""
    assert p.K_wheel_f == pytest.approx(85000.0 * 0.62**2)
    assert p.K_wheel_f != pytest.approx(handling_routes.WHEEL_RATE_DEFAULTS_N_PER_M["K_wheel_f"])


def test_one_axle_supplied_by_its_alias_is_not_called_assumed():
    """K_spring_f means exactly what K_wheel_f means, so the front axle has a rate the caller sent."""
    pdump = {**BARE_CAR, "K_spring_f": 45000.0}

    notices = " ".join(
        n.message for n in handling_routes._assumption_notices(pdump, handling_routes._DIAGRAM_AFFECTS)
    )

    assert "K_wheel_f was not supplied" not in notices
    assert "K_wheel_r was not supplied" in notices


def test_a_partial_wheel_rate_is_named_on_the_axle_that_is_missing():
    notices = " ".join(
        n.message
        for n in handling_routes._assumption_notices(
            {**BARE_CAR, "K_wheel_f": 45000.0}, handling_routes._DIAGRAM_AFFECTS
        )
    )

    assert "K_wheel_f was not supplied" not in notices
    assert "K_wheel_r was not supplied" in notices


def test_the_scenario_endpoint_carries_the_same_notices():
    out = _scenario({"params": dict(BARE_CAR)})

    notice = _rate_notices(out)
    assert "K_wheel_f" in notice and "K_wheel_r" in notice


def test_the_unsprung_mass_notice_is_unchanged_beside_the_new_one():
    """The disclosure that was already there still reads as it did; the rate notice is added to it."""
    out = _diagram({"params": dict(BARE_CAR)})
    joined = " ".join(out["assumptions_warnings"])

    assert "Unsprung mass m_uf was not supplied: 100.0 kg per front axle assumed" in joined
    assert "Wheel rate K_wheel_f was not supplied" in joined
