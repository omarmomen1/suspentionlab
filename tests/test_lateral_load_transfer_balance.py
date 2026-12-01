"""Independent steady-state lateral load transfer check for the 14-DOF solver.

Declared BEFORE running the fixed solver (honest disclosure: the tolerance was
fixed after a first measurement of the unfixed solver showed +46 %):
  In a steady turn with no aero, total lateral load transfer from the inside to
  the outside wheels equals m * ay * h_cg / track (moment balance about the
  ground contact line; closed form, not read from the solver).
  Tolerance: measured within +/-10 % of that value, last 0.3 s of a 6 s run.
"""
import numpy as np
import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicVehicleParams,
    solve_transient_maneuver,
)


@pytest.mark.parametrize("v0,steer_deg", [(20.0, 3.0), (30.0, 2.0), (20.0, 6.0)])
def test_steady_lateral_load_transfer_matches_moment_balance(v0, steer_deg):
    p = DynamicVehicleParams()
    sim = DynamicLapSimulator(p)
    p.aero_map.evaluate = lambda *a, **k: (0.0, 1.0, 0.42)
    r = solve_transient_maneuver(
        sim, "STEP_STEER", initial_speed_mps=v0, duration_s=6.0, steer_amplitude_deg=steer_deg
    )
    n = len(r.times)
    tail = slice(n - 30, n)
    wl = r.wheel_loads_n
    left = (wl[0] + wl[2])[tail].mean()
    right = (wl[1] + wl[3])[tail].mean()
    ay = np.abs(r.lateral_g[tail]).mean() * 9.80665
    track = 0.5 * (p.tw_f_m + p.tw_r_m)
    expected = p.mass_kg * ay * p.cg_height_m / track
    measured = abs(left - right) / 2.0
    assert ay > 0.5
    assert abs(measured - expected) <= 0.10 * expected, (
        f"measured {measured:.0f} N vs m*ay*h/track {expected:.0f} N"
    )
