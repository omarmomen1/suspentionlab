"""A solver with no closure concept must not borrow a convergence verdict.

The transient maneuver solver integrates a fixed duration and has no lap to close: `dynamic_lap_sim.py`
contains no seam, closure or cyclic concept at all. Its result used to reach the page with no
`solver_converged` key, and the page defaulted that to true, so a maneuver rendered as CONVERGED with
a sentence explaining that no cyclic closure was required. A verdict nobody produced, dressed in prose.

These tests pin the honest shape: the result says no verdict applies, the serialiser does not invent
one, and a real refusal is still a refusal.
"""
import numpy as np

from suspensionlab.backend.api.routes.lap_sim_routes import _result_to_dict
from suspensionlab.physics.dynamic_lap_sim import TransientManeuverResult


def _maneuver_result() -> TransientManeuverResult:
    return TransientManeuverResult(
        maneuver_type="STEP_STEER",
        duration_s=1.0,
        times=np.array([0.0, 0.5, 1.0]),
        speeds=np.array([30.0, 30.0, 30.0]),
    )


def test_a_maneuver_result_states_no_convergence_verdict():
    d = _maneuver_result().to_dict()
    assert "solver_converged" in d, "the key must be present and say None, not be absent"
    assert d["solver_converged"] is None
    assert d["closure_residual_ms"] is None
    assert d["cyclic_passes_used"] is None
    # A fact about the record, not a claim about the solver: a transient integration can diverge and
    # this result has no flag that would tell you whether it did.
    assert "does not carry a convergence verdict" in d["verdict_basis"]
    assert "closes no seam" in d["verdict_basis"]
    # The sentence that follows the seam clause now comes from integration_completed; a result that
    # does not track it must say so rather than assert the integration behaved.
    assert "does not report whether the integration completed" in d["verdict_basis"]
    assert "applies" not in d["verdict_basis"]


def test_a_real_refusal_is_still_a_refusal():
    """Unknown must not swallow a genuine refusal: False still refuses, and still says so."""

    class Refused:
        model_version = "test"
        solver_converged = False
        lap_completed = True
        solver_warnings = []
        max_speed_kmh = 0.0
        avg_speed_kmh = 0.0
        distances = np.array([0.0, 1.0])
        curvatures = np.array([0.0, 0.0])
        closure_residual_ms = 0.4
        cyclic_passes_used = 3
        cyclic_tolerance_ms = 0.01

        def __getattr__(self, name):
            # Anything the serialiser asks for that this stand-in does not model is absent, which is
            # the condition under test: the serialiser must not turn absence into a verdict.
            return None

    d = _result_to_dict(Refused())
    assert d["solver_converged"] is False
    assert d["status"] == "not_converged"
