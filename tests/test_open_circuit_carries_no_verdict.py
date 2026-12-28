"""An open circuit has no seam to close, so it has no convergence verdict to give.

The solver makes a single forward/backward pass when the circuit is open. The field said True, so the
page printed CONVERGED over a run that never iterated, and CONVERGED is the one word a reader takes
as "this number can be trusted". None is the only value that says what is true, and the run now
carries a sentence saying why, because a None with no explanation is a shrug.
"""
import pytest

from suspensionlab.physics.lap_sim import LapSimVehicleParams, TrackSegment, simulate_lap


def _open_straight():
    # 300 m of straight, no curvature, no elevation: nothing to close and nothing to iterate on.
    return [TrackSegment(distance=float(d), curvature=0.0, elevation=0.0, bank_angle=0.0) for d in range(0, 302, 2)]


def test_an_open_circuit_reports_no_verdict():
    res = simulate_lap(vehicle=LapSimVehicleParams(), track=_open_straight(), is_closed=False,
                       v_start=15.0, compute_surface=False)
    assert res.solver_converged is None, (
        f"an open circuit reported solver_converged={res.solver_converged!r}; nothing iterated, so "
        f"there is no verdict to give"
    )


def test_it_says_why_there_is_no_verdict():
    res = simulate_lap(vehicle=LapSimVehicleParams(), track=_open_straight(), is_closed=False,
                       v_start=15.0, compute_surface=False)
    assert any("No convergence verdict applies" in w for w in res.solver_warnings), res.solver_warnings
    basis = res.verdict_basis
    assert "single forward/backward pass" in basis, basis
    assert "model output, not a solved equilibrium" in basis, basis


def test_a_closed_circuit_still_earns_its_verdict_on_the_residual():
    """The other half: a closed circuit must keep reporting a verdict measured on its own residual."""
    res = simulate_lap(vehicle=LapSimVehicleParams(), track="spa", is_closed=True, compute_surface=False)
    assert res.solver_converged is not None, "a closed circuit must carry a verdict"
    assert isinstance(res.solver_converged, bool)
    assert "|v(0) - v(end)|" in res.verdict_basis, res.verdict_basis
    assert ("converged" in res.verdict_basis.lower())
