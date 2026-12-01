"""Independent vertical force balance check for the 14-DOF solver.

Declared BEFORE running (tolerances are not tuned to any result):
  In a straight run with constant aero lift coefficient, the sum of the four
  tyre normal loads must equal vehicle weight + aerodynamic downforce, since
  the vertical forces on the whole car must balance when it is not heaving.
  Tolerance: |sum(Fz) - (m*g + DF)| <= 0.5 % of (m*g + DF), averaged over the
  last 0.5 s of a 5 s run.  With cl = 0 the same balance must hold (<= 0.5 % of m*g).
The expected value is closed form (Newton, vertical balance), not read from the solver.
"""
import numpy as np
import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicVehicleParams,
    solve_transient_maneuver,
)

G = 9.80665


def _run(v0, cl):
    p = DynamicVehicleParams()
    sim = DynamicLapSimulator(p)
    p.aero_map.evaluate = lambda *a, **k: (cl, 1.0, 0.42)
    r = solve_transient_maneuver(
        sim, "STEP_STEER", initial_speed_mps=v0, duration_s=5.0, steer_amplitude_deg=0.0
    )
    n = len(r.times)
    tail = slice(n - 50, n)
    total = r.wheel_loads_n.sum(axis=0)[tail].mean()
    q = 0.5 * p.air_density * p.frontal_area_m2 * (r.speeds[tail] ** 2)
    return total, p.mass_kg * G, (cl * q).mean()


@pytest.mark.parametrize("v0", [20.0, 40.0])
def test_wheel_load_sum_equals_weight_without_aero(v0):
    total, w, _ = _run(v0, 0.0)
    assert abs(total - w) <= 0.005 * w


@pytest.mark.parametrize("v0", [20.0, 40.0])
def test_wheel_load_sum_equals_weight_plus_downforce(v0):
    total, w, df = _run(v0, 2.0)
    expected = w + df
    assert abs(total - expected) <= 0.005 * expected, (
        f"sum Fz {total:.0f} N vs weight+downforce {expected:.0f} N"
    )
