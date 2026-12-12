"""A maneuver result has to say whether its integration finished, and never imply it did.

The field is three-valued: True completed, False did not, None this path does not report it. The
defect being replaced is a two-valued field defaulting to "fine": a result from a path that does not
track completion said completed, and a diverged run was indistinguishable from a clean one.
"""
import numpy as np

from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicVehicleParams,
    TransientManeuverResult,
    solve_transient_maneuver,
)


def test_an_unreported_result_says_unknown_and_never_completed():
    result = TransientManeuverResult(maneuver_type="STEP_STEER", duration_s=1.0)
    assert result.integration_completed is None
    d = result.to_dict()
    assert d["integration_completed"] is None
    assert "does not report whether the integration completed" in d["verdict_basis"]
    assert "completed over the requested duration" not in d["verdict_basis"]


def test_a_completed_run_says_so_without_claiming_more():
    d = TransientManeuverResult(
        maneuver_type="STEP_STEER", duration_s=1.0, integration_completed=True
    ).to_dict()
    assert d["integration_completed"] is True
    assert "The integration completed over the requested duration" in d["verdict_basis"]
    assert "separate question this record does not answer" in d["verdict_basis"]


def test_a_failed_integration_says_the_numbers_are_not_a_result():
    d = TransientManeuverResult(
        maneuver_type="STEP_STEER", duration_s=1.0, integration_completed=False
    ).to_dict()
    assert d["integration_completed"] is False
    assert "did not complete" in d["verdict_basis"]
    assert "not a result" in d["verdict_basis"]


def test_the_solver_states_completion_from_the_values_it_produced():
    """Driven through the real solver, not asserted about the class."""
    sim = DynamicLapSimulator(params=DynamicVehicleParams())
    result = solve_transient_maneuver(sim, maneuver_type="STEP_STEER", initial_speed_mps=30.0, duration_s=0.2)
    assert result.integration_completed is True, result.integration_completed
    assert np.all(np.isfinite(result.speeds))


def test_braking_to_a_standstill_is_a_finished_run_not_a_failed_one():
    """The one early exit that looks like a failure and is not: the braking maneuver stops on its own
    end condition. It must report completed, or every threshold-braking run reads as a failed
    integration."""
    sim = DynamicLapSimulator(params=DynamicVehicleParams())
    result = solve_transient_maneuver(
        sim, maneuver_type="THRESHOLD_BRAKING", initial_speed_mps=30.0, duration_s=10.0
    )
    assert result.integration_completed is True, result.integration_completed
    assert result.duration_s < 10.0, "the run stopped on its own condition rather than the duration"
