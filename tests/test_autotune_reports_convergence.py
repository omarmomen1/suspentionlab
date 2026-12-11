"""POST /auto-tune must not report a stopped search as a converged one.

``routes/optimize.py`` decided the verdict with ``if res.success or res.fun < 1e5``. The
second half of that is not a verdict. L-BFGS-B reports ``success=False`` when it hits its
iteration limit, when the line search fails, or when it cannot make progress on a flat
objective, and the cost at the point it stopped at is small whenever the objective is small -
the weighted RMS body acceleration of any comfortable car is a small number by construction.
So a search that stopped was returned as ``status: success`` with the point it stopped at
named ``optimal_ks`` and ``optimal_c`` and a message that said it had converged.

The route is called directly, with the optimiser stubbed, so what is asserted here is the
verdict the route draws from the optimiser's own report, not the physics.
"""

import asyncio

import scipy.optimize

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest


class _Stop:
    """What L-BFGS-B returns when it runs out of iterations with a small cost.

    The coordinates are the optimiser's own: the route searches both variables over [0, 1].
    """

    success = False
    fun = 900.0
    x = [0.5, 0.5]
    nit = 300
    message = "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."


class _Converged:
    success = True
    fun = 880.0
    x = [0.05, 0.0]
    nit = 41
    message = "CONVERGENCE: REL_REDUCTION_OF_F <= FACTR*EPSMCH"


def _request() -> OptimizeRequest:
    return OptimizeRequest(
        params={
            "m_s": 300.0,
            "m_u": 35.0,
            "k_s": 25_000.0,
            "c": 2_050.0,
            "k_t": 200_000.0,
            "MR": 0.85,
            "c_t": 0.0,
        },
        profile={"profile_type": "step", "amplitude": 0.05, "frequency": 2.0, "duration": 5.0},
        max_travel=0.08,
    )


def _run(stub):
    original = scipy.optimize.minimize
    scipy.optimize.minimize = lambda *a, **k: stub
    try:
        return asyncio.run(
            optimize_routes.auto_tune_suspension(
                _request(), user=None, gate=None
            )
        )
    finally:
        scipy.optimize.minimize = original


def test_a_stopped_search_is_not_a_success():
    body = _run(_Stop())

    assert body["status"] == "failed"
    assert body["failure_type"] == "not_converged"
    assert "optimal_ks" not in body, "an unconverged point must not be named optimal"
    assert "optimal_c" not in body
    assert "onverged" not in body["message"], body["message"]
    assert _Stop.message in body["message"]


def test_the_best_point_reached_is_still_reported_under_its_own_name():
    body = _run(_Stop())

    assert {"best_ks_reached", "best_c_reached", "reported_rms"} <= set(body), body
    # The number is the model's own at that point, re-evaluated over the page's own window,
    # not the optimiser's internal cost: an internal cost is not a number the page can show.
    assert "best_cost_reached" not in body
    assert body["iterations"] == _Stop.nit


def test_a_converged_search_is_still_a_success():
    body = _run(_Converged())

    assert body["status"] == "success", body
    assert body["improved"] is True, body
    assert "failure_type" not in body
    assert body["reported_rms"] < body["start_rms"]
