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


def _request(max_travel: float = 0.08) -> OptimizeRequest:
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
        max_travel=max_travel,
    )


def _run(stub, max_travel: float = 0.08):
    """Call the route with the optimiser replaced.

    The route searches in normalised coordinates - both variables run over [0, 1], because the
    spring rate and the damper differ by four orders of magnitude and L-BFGS-B cannot take a
    step that suits both - so a stand-in for the optimiser answers in those coordinates too.
    ``stub`` is given the point it was started from and returns the result it wants the route
    to read.
    """
    original = scipy.optimize.minimize
    scipy.optimize.minimize = lambda objective, x0, **kwargs: stub(x0)
    try:
        return asyncio.run(
            optimize_routes.auto_tune_suspension(_request(max_travel), user=None, gate=None)
        )
    finally:
        scipy.optimize.minimize = original


def test_a_start_that_is_already_optimal_is_reported_as_no_improvement():
    """Start one: the optimiser converges and hands back the point it was given."""
    # The optimiser comes back with the caller's own setup: the coordinates are the search's
    # own, so this is the physical start mapped into them.
    start = [(START_KS - 5_000.0) / 195_000.0, (START_C - 500.0) / 19_500.0]
    body = _run(lambda x0: _Result(start, fun=900.0, nit=1), max_travel=0.2)

    assert body["status"] == "no_improvement", body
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
    assert body["improved"] is False
    assert body.get("bound_hits") == {}


def test_a_converged_search_that_improves_is_not_called_no_improvement():
    """Start two: a real move, and a better number than the one the caller has."""
    body = _run(lambda x0: _Result([0.02, 0.0], fun=880.0))

    assert body["status"] == "success", body
    assert body["no_improvement"] is False, body
    assert body["improved"] is True, body
    assert "reason" not in body, "a converged search that moved has nothing to explain"
    assert "k_s" not in body.get("bound_hits", {}), (
        "the spring rate came back inside its range, so it must not be called a box bound: "
        f"{body.get('bound_hits')!r}"
    )
    assert body["message"].startswith("Converged in 12 iterations"), body["message"]


def test_an_optimum_on_the_box_says_which_bound_it_sits_on():
    """Start three: the answer is the softest spring the box allows."""
    body = _run(lambda x0: _Result([0.0, 0.0], fun=870.0), max_travel=0.2)

    assert body["status"] == "success", body
    assert "box bound" in body["message"], (
        "a point on the edge of the box is not an interior optimum, and the message does not "
        f"say so: {body['message']!r}"
    )
    assert "k_s at its lower bound" in body["message"], body["message"]
    assert body.get("bound_hits", {}).get("k_s") == "lower", (
        f"the point sits on the lower k_s bound; got {body.get('bound_hits')!r}"
    )
    assert body["no_improvement"] is False, body


def test_a_stopped_search_reports_the_bound_its_best_point_sits_on():
    """A stopped search still names where it got to, including a box edge."""
    def stopped(x0):
        result = _Result([0.0, 0.2], fun=900.0, nit=300)
        result.success = False
        result.message = "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."
        return result

    body = _run(stopped)

    assert body["status"] == "failed", body
    assert body["failure_type"] == "not_converged", body
    assert body.get("bound_hits", {}).get("k_s") == "lower", body.get("bound_hits")
    assert body["best_ks_reached"] == 5_000.0
    assert "optimal_ks" not in body, "a stopped search has no optimum to name"
