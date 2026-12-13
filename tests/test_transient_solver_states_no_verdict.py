"""A completed transient lap must not arrive at a reader as a convergence verdict.

`dynamic_lap_sim.py` integrates a lap and either reaches the end or stops; it computes no convergence
measure. Its result nevertheless carries `solver_converged = bool(lap_completed)` (line 2473) and its
dataclass default is `True` (line 2024), so a completed run states the strongest possible verdict about
a measurement nothing made. Both of those are in a frozen physics file and wait for a re-certification
batch; this test pins the served claim, which is the one a reader acts on.

What the wire must say: None for a completed transient run, with a basis sentence that says the solver
computes no convergence measure; False for a run that stopped, because a run that did not finish is not
converged either. A quasi-steady result is untouched - it measures a cyclic residual and states its own
verdict.
"""
from suspensionlab.backend.api.routes.lap_sim_routes import _result_to_dict
from suspensionlab.physics.dynamic_lap_sim import DynamicLapResult, LapSimulationOutcome


def test_a_completed_transient_lap_reports_no_verdict():
    served = _result_to_dict(DynamicLapResult(total_time=87.1, lap_completed=True))
    assert served["lap_completed"] is True
    assert served["lap_time_s"] == 87.1, "the lap time is a real number and still prints"
    assert served["solver_converged"] is None, "a solver that measures no convergence must claim none"
    basis = served["verdict_basis"] or ""
    assert "computes no convergence measure" in basis
    assert "lap_completed says which" in basis


def test_a_stopped_transient_lap_reports_false_not_none():
    served = _result_to_dict(
        DynamicLapResult(
            total_time=29.46,
            lap_completed=False,
            outcome=LapSimulationOutcome.PHYSICAL_INSTABILITY,
            solver_converged=True,  # the stale flag the boundary must not repeat
            termination_reason="spin-out at 36% distance",
        )
    )
    assert served["solver_converged"] is False
    assert served["lap_time_s"] is None
