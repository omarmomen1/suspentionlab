"""
tests/test_setup_constraints_declared_are_enforced.py
=====================================================
A constraint the optimiser advertises has to be one it applies.

SetupConstraints declares fifteen bounds. Three of them - susp_travel_front_max_mm,
susp_travel_rear_max_mm and tire_load_variation_max_n - were never compared against anything:
check_constraints() read the ride heights, the ARB rates, the ride frequencies and the aero balance,
and stopped. A caller who set a 20 mm travel limit and got all_hard_satisfied: True was told a setup
passed a check that never ran, which is the same defect as a green that does not mean what it appears
to mean.

Both figures come from telemetry check_constraints already receives, so neither needs a new solver
output: peak suspension travel is the static ride height less the lowest ride height in the lap
trace, and tire load variation is the largest peak-to-peak swing of a single corner's load.

With no lap telemetry there is nothing to compare, and the three are reported as not evaluated rather
than quietly counted as satisfied.
"""
from types import SimpleNamespace

import numpy as np

from suspensionlab.physics.constraint_optimizer import ConstraintDrivenOptimizer, SetupConstraints


def _vehicle(static_front_mm=50.0, static_rear_mm=60.0):
    sus = SimpleNamespace(
        ride_height_front=static_front_mm,
        ride_height_rear=static_rear_mm,
        k_arb_front=10000.0,
        k_arb_rear=8000.0,
        k_spring_front=40000.0,
        k_spring_rear=45000.0,
    )
    mp = SimpleNamespace(total_mass=800.0, weight_dist_front=0.44, weight_dist_rear=0.56)
    aero = SimpleNamespace(cop_fraction=0.45)
    return SimpleNamespace(suspension=sus, mass_props=mp, aero=aero)


def _lap(front_rh, rear_rh, wheel_loads):
    n = len(front_rh)
    return SimpleNamespace(
        ride_height_front=np.asarray(front_rh, dtype=float),
        ride_height_rear=np.asarray(rear_rh, dtype=float),
        wheel_loads_n=np.asarray(wheel_loads, dtype=float).reshape(4, n),
    )


def _result(constraints, lap):
    opt = ConstraintDrivenOptimizer()
    return opt.check_constraints(_vehicle(), {}, constraints, lap_result=lap)


def test_front_travel_over_the_limit_fails_the_setup():
    """50 mm static, dipping to 25 mm, against a 20 mm limit: 25 mm of travel, so it must fail."""
    lap = _lap(front_rh=[50.0, 40.0, 25.0, 35.0], rear_rh=[60.0] * 4,
               wheel_loads=[[4000.0] * 4, [4000.0] * 4, [4000.0] * 4, [4000.0] * 4])
    out = _result(SetupConstraints(susp_travel_front_max_mm=20.0), lap)

    assert out["susp_travel_front"]["satisfied"] is False, out.get("susp_travel_front")
    assert out["all_hard_satisfied"] is False, out


def test_rear_travel_over_the_limit_fails_the_setup():
    lap = _lap(front_rh=[50.0] * 4, rear_rh=[60.0, 50.0, 30.0, 45.0],
               wheel_loads=[[4000.0] * 4, [4000.0] * 4, [4000.0] * 4, [4000.0] * 4])
    out = _result(SetupConstraints(susp_travel_rear_max_mm=20.0), lap)

    assert out["susp_travel_rear"]["satisfied"] is False, out.get("susp_travel_rear")
    assert out["all_hard_satisfied"] is False, out


def test_tire_load_variation_over_the_limit_fails_the_setup():
    """One corner swings 2000 -> 5500 N, a 3500 N peak-to-peak against a 3000 N limit."""
    lap = _lap(front_rh=[50.0] * 4, rear_rh=[60.0] * 4,
               wheel_loads=[[2000.0, 3000.0, 5500.0, 4000.0],
                            [4000.0] * 4, [4000.0] * 4, [4000.0] * 4])
    out = _result(SetupConstraints(tire_load_variation_max_n=3000.0), lap)

    assert out["tire_load_variation"]["satisfied"] is False, out.get("tire_load_variation")
    assert out["all_hard_satisfied"] is False, out


def test_travel_inside_the_limit_still_passes():
    """8 mm of travel against a 20 mm limit: it must stay satisfied."""
    lap = _lap(front_rh=[50.0, 46.0, 42.0, 48.0], rear_rh=[60.0] * 4,
               wheel_loads=[[4000.0] * 4, [4000.0] * 4, [4000.0] * 4, [4000.0] * 4])
    out = _result(SetupConstraints(susp_travel_front_max_mm=20.0), lap)

    assert out["susp_travel_front"]["satisfied"] is True, out.get("susp_travel_front")
    assert out["all_hard_satisfied"] is True, out


def test_without_telemetry_the_three_are_reported_as_not_evaluated():
    out = _result(SetupConstraints(), None)

    assert out["all_hard_satisfied"] is True, out
    joined = " ".join(out["not_evaluated"])
    assert "susp_travel_front_max_mm" in joined, joined
    assert "susp_travel_rear_max_mm" in joined, joined
    assert "tire_load_variation_max_n" in joined, joined
