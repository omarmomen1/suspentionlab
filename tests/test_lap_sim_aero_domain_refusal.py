"""A lap whose front ride height leaves the aero map's declared domain is refused, not reported.

The 14-DOF lap evaluates the aero map at the front and rear ride heights the attitude produces.
Outside the domain the map declares, that evaluation is an extrapolation, and the lap was being
reported as a result anyway. These tests pin the refusal: the limit that was crossed, how many
samples crossed it, and the excursion, in the same 422 shape the other refusals in this route use.

Nothing here changes the solver, the domain, or the clamp at 5.0 mm. A sample sitting on that
clamp cannot say how far below the floor it really was, so the message says "at least" and this
file asserts that wording rather than inventing a depth.
"""
from __future__ import annotations

import types

import numpy as np
import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import lap_sim_routes
from suspensionlab.physics.dynamic_lap_sim import DynamicVehicleParams


def _result(front):
    return types.SimpleNamespace(
        ride_height_front=np.asarray(front, dtype=float),
        ride_height_rear=np.asarray(front, dtype=float),
        times=np.array([]),
        wheel_loads_n=np.zeros((4, 0)),
    )


def _params(floor=20.0, ceiling=120.0):
    return types.SimpleNamespace(
        aero_map=types.SimpleNamespace(rh_min_mm=floor, rh_max_mm=ceiling)
    )


def _message(front, floor=20.0, ceiling=120.0):
    breach = lap_sim_routes._aero_domain_breach(_result(front), _params(floor, ceiling))
    assert breach is not None, "expected a breach"
    return breach, lap_sim_routes._aero_domain_refusal_message(breach)


# ---------------------------------------------------------------------------
# Inside the domain: nothing happens
# ---------------------------------------------------------------------------

def test_a_lap_inside_the_domain_is_not_refused():
    assert lap_sim_routes._aero_domain_breach(_result([30.0, 25.0, 40.0]), _params()) is None


def test_a_lap_with_no_logged_ride_heights_is_not_refused():
    assert lap_sim_routes._aero_domain_breach(_result([]), _params()) is None


def test_the_default_solver_params_declare_the_domain_the_refusal_uses():
    p = DynamicVehicleParams()
    assert p.aero_map.rh_min_mm == pytest.approx(20.0)
    assert p.aero_map.rh_max_mm == pytest.approx(120.0)


# ---------------------------------------------------------------------------
# Below the floor
# ---------------------------------------------------------------------------

def test_a_lap_below_the_floor_is_refused_with_its_count_and_its_depth():
    breach, message = _message([30.0, 18.0, 15.0, 12.5])
    assert breach["limit"] == "below_floor"
    assert breach["samples"] == 4
    assert breach["samples_below_floor"] == 3
    assert breach["samples_above_ceiling"] == 0
    assert breach["worst_front_ride_height_mm"] == pytest.approx(12.5)
    assert breach["excursion_at_least_mm"] == pytest.approx(7.5)
    assert breach["at_solver_clamp"] is False
    assert "3 of 4 samples are below 20.0 mm" in message
    assert "12.500 mm" in message
    assert "7.500 mm below the floor" in message
    assert "at least" not in message


def test_a_sample_on_the_solver_clamp_says_at_least_and_nothing_more_precise():
    breach, message = _message([30.0, 5.0, 5.0])
    assert breach["at_solver_clamp"] is True
    assert breach["worst_front_ride_height_mm"] == pytest.approx(5.0)
    assert breach["excursion_at_least_mm"] == pytest.approx(15.0)
    assert "which is the solver clamp, so it is at least 15.000 mm below the floor" in message
    # the post-clamp value cannot support a precise depth, so no precise depth is stated
    assert "exactly" not in message


# ---------------------------------------------------------------------------
# Above the ceiling
# ---------------------------------------------------------------------------

def test_a_lap_above_the_ceiling_is_refused_at_the_other_end():
    breach, message = _message([30.0, 130.0, 150.0])
    assert breach["limit"] == "above_ceiling"
    assert breach["samples_above_ceiling"] == 2
    assert breach["worst_front_ride_height_mm"] == pytest.approx(150.0)
    assert breach["excursion_at_least_mm"] == pytest.approx(30.0)
    assert "2 of 3 samples are above 120.0 mm" in message
    assert "30.000 mm above the ceiling" in message


# ---------------------------------------------------------------------------
# The domain is the map's, not a constant in the route
# ---------------------------------------------------------------------------

def test_the_refusal_follows_the_maps_own_domain_rather_than_a_hardcoded_one():
    assert lap_sim_routes._aero_domain_breach(_result([22.0]), _params(floor=20.0)) is None
    breach = lap_sim_routes._aero_domain_breach(_result([22.0]), _params(floor=25.0))
    assert breach is not None
    assert breach["declared_domain_mm"]["min"] == pytest.approx(25.0)
    assert breach["excursion_at_least_mm"] == pytest.approx(3.0)


def test_the_message_names_both_ends_of_the_declared_domain():
    _, message = _message([10.0])
    assert "(20.0-120.0 mm)" in message


# ---------------------------------------------------------------------------
# The route refuses instead of returning the lap
# ---------------------------------------------------------------------------

def _request():
    return {
        "distances": [0.0, 50.0, 100.0, 150.0],
        "curvatures": [0.0, 0.01, 0.01, 0.0],
    }


def test_the_route_raises_422_instead_of_reporting_the_lap(monkeypatch):
    monkeypatch.setattr(
        lap_sim_routes, "solve_dynamic_lap", lambda sim, track: _result([30.0, 14.0, 5.0])
    )
    with pytest.raises(HTTPException) as excinfo:
        lap_sim_routes._solve_dynamic_lap_payload(_request())
    assert excinfo.value.status_code == 422
    assert isinstance(excinfo.value.detail, str)
    assert excinfo.value.detail.startswith("Lap not reported:")
    assert "below 20.0 mm" in excinfo.value.detail


def test_a_lap_inside_the_domain_still_reaches_the_payload_builder(monkeypatch):
    """No false refusal: the inside-domain lap goes on to the normal result path."""
    monkeypatch.setattr(
        lap_sim_routes, "solve_dynamic_lap", lambda sim, track: _result([30.0, 45.0, 60.0])
    )
    called = {}

    def _fake_to_dict(result):
        called["yes"] = True
        return {"telemetry": {}}

    monkeypatch.setattr(lap_sim_routes, "_result_to_dict", _fake_to_dict)
    payload = lap_sim_routes._solve_dynamic_lap_payload(_request())
    assert called.get("yes") is True
    assert "telemetry" in payload
