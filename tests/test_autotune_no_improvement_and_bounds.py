"""Auto-Tune must say when the start is already the answer, and when the answer is on the box.

Two things were missing from the response. A search that converged without moving off the
starting spring rate and damper came back as ``status: success`` with ``optimal_ks`` and
``optimal_c`` equal to the start and a message that said it converged - true, and useless to a
caller who has to diff the numbers to find out that nothing was proposed. And an answer that
lands on the edge of the ``(k_s, c)`` box was returned as if it were an interior optimum, with
nothing saying the true optimum may lie outside the range Auto-Tune searches.

The route is called directly with the optimiser stubbed, the same way
``test_autotune_reports_convergence.py`` does it, so what is asserted here is what the route
says about the optimiser's report - not the physics. No solver option, bound or golden number
is touched by these cases.
"""

import asyncio

import scipy.optimize

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest

START_KS = 25_000.0
START_C = 2_050.0


class _Result:
    """A stand-in for what L-BFGS-B returns, in the shapes this route has to describe."""

    def __init__(self, x, fun, nit=12, message="CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL"):
        self.success = True
        self.x = list(x)
        self.fun = fun
        self.nit = nit
        self.message = message


def _request() -> OptimizeRequest:
    return OptimizeRequest(
        params={
            "m_s": 300.0,
            "m_u": 35.0,
            "k_s": START_KS,
            "c": START_C,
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
            optimize_routes.auto_tune_suspension(_request(), user=None, gate=None)
        )
    finally:
        scipy.optimize.minimize = original


def test_a_start_that_is_already_optimal_is_reported_as_no_improvement():
    """Start one: the optimiser converges and hands back the point it was given."""
    body = _run(_Result([START_KS, START_C], fun=900.0, nit=1))

    assert body["status"] == "success", body
    assert "No improvement proposed" in body["message"], (
        "the optimiser returned the starting point, so there was nothing to propose, and the "
        f"message does not say so: {body['message']!r}"
    )
    assert body["no_improvement"] is True, (
        f"the optimiser returned the starting point; the response said {body!r}"
    )
    assert "already at the optimum" in body["reason"], body.get("reason")
    # Nothing is invented: the point returned is the start, under the names it always had.
    assert body["optimal_ks"] == START_KS
    assert body["optimal_c"] == START_C
    assert body.get("bound_hits") == {}


def test_an_interior_optimum_is_not_called_no_improvement():
    """Start two: a real move, away from every bound."""
    body = _run(_Result([34_000.0, 2_400.0], fun=880.0))

    assert body["status"] == "success", body
    assert body["no_improvement"] is False, body
    assert "reason" not in body, "a converged search that moved has nothing to explain"
    assert body.get("bound_hits") == {}, body.get("bound_hits")
    assert body["optimal_ks"] == 34_000.0
    assert body["optimal_c"] == 2_400.0
    assert body["message"].startswith("Converged in 12 iterations"), body["message"]


def test_an_optimum_on_the_box_says_which_bound_it_sits_on():
    """Start three: the answer is the softest spring the box allows."""
    body = _run(_Result([5_000.0, 2_100.0], fun=870.0))

    assert body["status"] == "success", body
    assert "box bound" in body["message"], (
        "a point on the edge of the box is not an interior optimum, and the message does not "
        f"say so: {body['message']!r}"
    )
    assert "k_s at its lower bound" in body["message"], body["message"]
    assert body.get("bound_hits") == {"k_s": "lower"}, (
        f"the point sits on the lower k_s bound; got {body.get('bound_hits')!r}"
    )
    assert body["no_improvement"] is False, body


def test_a_stopped_search_reports_the_bound_its_best_point_sits_on():
    """A stopped search still names where it got to, including a box edge."""
    stopped = _Result([5_000.0, 2_520.0], fun=900.0, nit=300)
    stopped.success = False
    stopped.message = "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."

    body = _run(stopped)

    assert body["status"] == "failed", body
    assert body["failure_type"] == "not_converged", body
    assert body.get("bound_hits") == {"k_s": "lower"}, body.get("bound_hits")
    assert body["best_ks_reached"] == 5_000.0
    assert "optimal_ks" not in body, "a stopped search has no optimum to name"
