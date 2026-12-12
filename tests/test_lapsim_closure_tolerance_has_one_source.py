"""The cyclic closure tolerance is one name, not a number written in several places.

`CYCLIC_TOL_MS = 0.01` used to be declared inside `simulate_lap`, so the value that decides whether a
lap counts as closed existed only in that function: the warning the solver writes about it, and any
test that checks it, had to repeat the literal. A tolerance cited twice is two facts that can drift.

The constant is now `suspensionlab.physics.lap_sim.CYCLIC_CLOSURE_TOLERANCE_MS`. This test does not
assert the value - 0.01 is the tolerance and it is allowed to be - it asserts that what the solver
reports is the constant itself.
"""
from suspensionlab.physics.lap_sim import CYCLIC_CLOSURE_TOLERANCE_MS, simulate_lap

OVAL = [
    {"type": "straight", "length_m": 400.0, "radius_m": 0.0, "banking_deg": 0.0, "grade_pct": 0.0},
    {"type": "corner", "length_m": 125.6, "radius_m": 40.0, "banking_deg": 3.0, "grade_pct": 0.0},
    {"type": "straight", "length_m": 400.0, "radius_m": 0.0, "banking_deg": 0.0, "grade_pct": 0.0},
    {"type": "corner", "length_m": 125.6, "radius_m": 40.0, "banking_deg": 3.0, "grade_pct": 0.0},
]


def test_the_tolerance_is_a_module_constant():
    assert CYCLIC_CLOSURE_TOLERANCE_MS > 0.0


def test_a_refused_run_quotes_the_constant_it_was_judged_against():
    """A starting speed the loop cannot settle makes it refuse; the warning must quote the constant."""
    run = simulate_lap(segments=OVAL, is_closed=True, v_start=90.0)

    assert run.solver_converged is False
    warning = " ".join(run.solver_warnings)
    assert "Cyclic closure did not converge" in warning
    assert f"tolerance {CYCLIC_CLOSURE_TOLERANCE_MS} m/s" in warning
