"""The lap-sim page must publish the figure its CONVERGED verdict was measured on.

The QSS solver measures |v(0) - v(end)| on every cyclic pass and sets solver_converged from it, but
the number itself never left the solver: a converged run showed a pill and nothing else, and a failed
run showed a sentence. Worse, the solver then makes the two ends equal before storing the trace
(lap_sim.py, v_closed = min(v_sol[0], v_sol[-1])), so a consumer reading closure off the trace always
sees zero, on a failed run as much as a good one.

These tests pin the disclosure, not the clamp: the residual, the pass count and the tolerance reach
the contract and the route on both verdicts, and an open circuit says no closure was required.

They run on the FSAE circuit rather than on Spa or Silverstone, deliberately. The assertion is that
the residual the verdict was measured on reaches the wire, and that is a property of the disclosure
path rather than of the circuit: any closed loop the solver terminates on proves it. The reference
circuits are sampled at 21 to 23 m, which is wider than their own tightest corners (Spa's is 6.27 m),
so a solve there costs minutes per test - this file went from 9 s to about 130 s - without testing
anything more. The geometry question those circuits do test is in
tests/apexsim/test_reference_tracks_close.py, where it belongs.
"""
import numpy as np
import pytest

from suspensionlab.physics.lap_sim import ClosedLoopSimResult, simulate_lap
from suspensionlab.backend.api.routes.lap_sim_routes import _result_to_dict


def test_a_real_closed_circuit_reports_the_residual_the_verdict_used():
    """The residual is the verdict's own number, so the two must agree on a real solve."""
    run = simulate_lap(track="fsae", is_closed=True)

    assert run.closure_residual_ms is not None, "a closed circuit must report the residual it measured"
    # Neither the pass count nor the tolerance is asserted by value here. Both were restatements of the
    # solver's own inputs (CYCLIC_TOL_MS is a literal in lap_sim.py, and the pass count is whatever the
    # solver used), and nothing outside the solver says what either should be, so the audit classified
    # them as citations - a named source nothing verifies. What they were standing in for is checked
    # below: the contract carries both, and the verdict is exactly the comparison of the residual
    # against the tolerance.
    # The verdict is exactly the comparison of that residual against that tolerance.
    assert run.solver_converged is (run.closure_residual_ms <= run.cyclic_tolerance_ms)


def test_an_open_circuit_reports_no_residual_and_says_why():
    run = simulate_lap(track="fsae", is_closed=False)

    assert run.closure_residual_ms is None
    assert any("no cyclic closure is required" in w for w in run.solver_warnings)


def test_the_contract_carries_the_residual_and_passes():
    run = simulate_lap(track="fsae", is_closed=True)
    contract = run.to_contract_dict()

    assert contract["closure_residual_ms"] == pytest.approx(run.closure_residual_ms)
    assert contract["cyclic_passes_used"] == run.cyclic_passes_used
    assert contract["cyclic_tolerance_ms"] == pytest.approx(run.cyclic_tolerance_ms)


def test_the_route_carries_the_residual_on_a_refused_run():
    """A refusal that does not say how far off it was is not checkable.

    This exercises the route's failure dict. The success dict is covered at the contract level above:
    _result_to_dict's success path reads GGV arrays the endpoint attaches after the solve, so it cannot
    be driven from a bare result here without reproducing the endpoint.
    """
    run = simulate_lap(track="fsae", is_closed=True)
    run.solver_converged = False
    run.closure_residual_ms = 0.42
    run.solver_warnings = ["Cyclic closure did not converge"]

    payload = _result_to_dict(run)

    assert payload["solver_converged"] is False
    assert payload["status"] == "not_converged"
    assert payload["closure_residual_ms"] == pytest.approx(0.42)
    assert payload["lap_time_s"] is None
