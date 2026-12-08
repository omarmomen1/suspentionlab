"""A rejected candidate is not a loss of 1e6, and the penalty floor is not an optimum.

``calibration/optimizer.py`` returned ``1.0e6`` from the objective whenever the model could
not evaluate a point: an exception from the evaluator, or a non-finite loss. The search then
converged onto that floor, scipy reported success, and the run came back with
``success=True``, a converged status, ``best_loss = 1000000.0`` and a parameter vector that
was never evaluated. The penalty was handed back as the fit.

The penalty is still there, because Powell and Nelder-Mead need a number to move away from a
bad region, but it is never reported as a loss. The returned point is evaluated again before
it is reported, a point that cannot be evaluated marks its run failed, and when no run
returns an evaluable point the summary says so: OPTIMIZER_FAILED, ``best_loss`` NaN,
``best_point_verified`` False, and the rejections counted with their reasons.
"""

import math

from suspensionlab.calibration.optimizer import (
    MultiStartConvergenceStatus,
    MultiStartOptimizer,
)

#: The literal the objective used to return for a point it could not evaluate. Written out
#: rather than imported so this test imports only names master already has, and the
#: fail-before run reaches the number instead of an ImportError.
PENALTY_FLOOR = 1.0e6
from suspensionlab.calibration.registry import STANDARD_PARAMETER_REGISTRY
from suspensionlab.calibration.regularization import PhysicalRegularizer


def _optimizer(num_starts=3):
    registry = STANDARD_PARAMETER_REGISTRY
    return MultiStartOptimizer(
        registry=registry,
        regularizer=PhysicalRegularizer(registry=registry),
        num_starts=num_starts,
        max_iter=8,
    )


def test_unevaluable_best_point_is_not_reported_as_an_optimum():
    def never_evaluable(p_dict):
        raise FloatingPointError("ODE solver returned NaN")

    res = _optimizer().optimize(["spring_rate_front"], never_evaluable)

    # The number first, so the fail-before is a wrong value rather than a missing attribute.
    assert math.isnan(res.best_loss), f"best_loss was reported as {res.best_loss!r} (the penalty floor)"
    assert res.best_loss != PENALTY_FLOOR
    assert res.status == MultiStartConvergenceStatus.OPTIMIZER_FAILED
    assert res.best_point_verified is False
    assert res.rejected_evaluations > 0
    assert res.rejection_reasons
    assert "FloatingPointError" in res.rejection_reasons[0]
    assert all(not t.success for t in res.trajectories)
    assert all(t.point_verified is False for t in res.trajectories)
    # No fit exists, so there is no vector to hand back. Not the first starting vector.
    assert res.best_parameters is None


def test_a_real_optimum_is_still_reported():
    def quadratic(p_dict):
        k = p_dict["spring_rate_front"]
        return ((k - 36000.0) / 36000.0) ** 2

    res = _optimizer().optimize(["spring_rate_front"], quadratic)

    assert res.best_point_verified is True
    assert res.status != MultiStartConvergenceStatus.OPTIMIZER_FAILED
    assert math.isfinite(res.best_loss)
    assert res.rejected_evaluations == 0
    assert res.best_parameters["spring_rate_front"] > 0.0
