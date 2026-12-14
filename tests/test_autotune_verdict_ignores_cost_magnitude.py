"""The Auto-Tune verdict must not be a comparison on the cost's size.

``routes/optimize.py`` used to decide with ``if res.success or res.fun < 1e5``. The threshold
could not fire in the direction it looked like it guarded - the largest cost anywhere in the
route's own box is about 2.07, so 1e5 was ten thousand times the objective's scale - and it
made a stopped search report as converged. #456 and #484 removed it and made the verdict
follow the optimiser's own report.

``tests/test_autotune_reports_convergence.py`` already covers the response shape. What is
missing is a guard on the decision itself, and it is written against the decision rather than
one literal: a future ``res.fun < 1e6`` or ``res.fun > 1e4`` reintroduced beside ``res.success``
is the same defect with a different number, so the second test looks for a comparison on the
cost inside any branch that consults the optimiser's verdict, whatever the constant is.
"""

import ast
import asyncio
from pathlib import Path

import scipy.optimize

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest

OPTIMIZE_PY = Path(optimize_routes.__file__)


class _Stopped:
    """What L-BFGS-B returns when it stops without converging, at a chosen cost."""

    success = False
    x = [35_100.0, 2_520.0]
    nit = 300
    message = "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."

    def __init__(self, fun: float) -> None:
        self.fun = fun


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
            optimize_routes.auto_tune_suspension(_request(), user=None, gate=None)
        )
    finally:
        scipy.optimize.minimize = original


def test_a_stopped_search_is_not_converged_at_any_cost():
    """No cost is small enough to turn a stopped search into a converged one.

    One cost far below any plausible threshold, one at the objective's own scale and one far
    above it: a decision that compares the cost with a constant has to get one of them wrong.
    """
    for fun in (1e-9, 1.0, 1e3, 1e12):
        body = _run(_Stopped(fun))
        # A stopped search is never a success. The ruling names the status it gets when the
        # objective was still improving: budget_exhausted, a partial point that says so.
        assert body["status"] == "budget_exhausted", (fun, body)
        assert body["failure_type"] == "not_converged", (fun, body)
        assert "optimal_ks" not in body, (fun, body)
        assert body["best_evaluated_cost"] is not None, (fun, body)


def _cost_comparisons_in_verdict_branches(source: str) -> list[str]:
    """Comparisons on the cost's value inside any branch that consults ``success``.

    The defect is the shape, not the constant: a branch that reads the optimiser's verdict and
    then also decides on the size of ``fun``. Found by walking every ``if`` whose test mentions
    ``success`` and reporting any comparison inside it that touches ``fun``.
    """
    found: list[str] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        names = {
            n.attr if isinstance(n, ast.Attribute) else n.id
            for n in ast.walk(node.test)
            if isinstance(n, (ast.Attribute, ast.Name))
        }
        if "success" not in names:
            continue
        for sub in ast.walk(node.test):
            if not isinstance(sub, ast.Compare):
                continue
            sides = list(sub.comparators) + [sub.left]
            if any(isinstance(s, ast.Attribute) and s.attr == "fun" for s in sides):
                found.append(ast.unparse(sub))
    return found


def test_the_verdict_is_not_a_comparison_on_the_cost():
    found = _cost_comparisons_in_verdict_branches(OPTIMIZE_PY.read_text(encoding="utf-8"))
    assert not found, (
        "the Auto-Tune verdict compares the cost with a constant again, which makes a stopped "
        f"search depend on how small the number happens to be: {found}"
    )
