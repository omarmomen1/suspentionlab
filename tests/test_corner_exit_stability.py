"""CORNER_EXIT maneuver: a power-on corner exit with the steering unwinding must not lose the car,
and a spin must never be reported as an exit.

Declared BEFORE running (not tuned to results):
  Closed-loop driver (default): for v0 in {20, 25, 30, 40} m/s, both steering signs,
    max sideslip angle <= 15 deg and exit speed >= 0.9 * v0 and outcome == "CLEAN_EXIT".
  Open-loop driver (the old fixed-input probe): the result must carry an explicit outcome;
    when the car spins (sideslip > 30 deg or speed < 5 m/s) the outcome must be "SPIN_OR_TRACTION_LOSS",
    never "CLEAN_EXIT".
These are physical sanity criteria for 'the car exits the corner', not accuracy claims.
"""
import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicVehicleParams,
    solve_transient_maneuver,
)


def _run(v0, steer_deg, **kw):
    sim = DynamicLapSimulator(DynamicVehicleParams())
    return solve_transient_maneuver(
        sim, "CORNER_EXIT", initial_speed_mps=v0, duration_s=5.0, steer_amplitude_deg=steer_deg, **kw
    )


@pytest.mark.parametrize("steer_deg", [25.0, -25.0])
@pytest.mark.parametrize("v0", [20.0, 25.0, 30.0, 40.0])
def test_closed_loop_corner_exit_is_clean(v0, steer_deg):
    r = _run(v0, steer_deg)
    m = r.metrics
    assert m["driver_model"] == "closed_loop"
    assert m["max_sideslip_deg"] <= 15.0, m
    assert r.speeds[-1] >= 0.9 * v0, (r.speeds[-1], v0)
    assert m["maneuver_outcome"] == "CLEAN_EXIT"


def test_open_loop_spin_is_never_reported_as_a_clean_exit():
    r = _run(25.0, 25.0, driver_model="open_loop")
    m = r.metrics
    assert m["driver_model"] == "open_loop"
    assert "maneuver_outcome" in m
    spun = m["max_sideslip_deg"] > 30.0 or r.speeds[-1] < 5.0
    assert spun, "this input is expected to spin the open-loop car (documented probe)"
    assert m["maneuver_outcome"] == "SPIN_OR_TRACTION_LOSS"
