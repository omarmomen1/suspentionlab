"""Auto-Tune must not report a stopped search as a converged one.

``routes/optimize.py`` used to decide the verdict with ``if res.success or res.fun < 1e5``. The
second half of that is not a verdict: the weighted RMS body acceleration of any comfortable car
is a small number by construction, so a search that stopped was returned as a success with the
point it stopped at named ``optimal_ks``/``optimal_c``.

The route now reports the best point it actually evaluated, under that name, and only calls a
run converged when the optimiser met its own optimality condition with no bound active. The
model here is synthetic, so what is asserted is the verdict the route draws, not the physics.
"""

import asyncio
from types import SimpleNamespace

import scipy.optimize

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest


class _Stop:
    """What L-BFGS-B returns when it runs out of iterations with a small cost."""

    success = False
    fun = 900.0
    x = [35_100.0, 2_520.0]
    nit = 60
    message = "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."


def _model(p, profile):
    return SimpleNamespace(rms_body_accel_wk=0.9, peak_susp_travel=0.05)


def _request() -> OptimizeRequest:
    return OptimizeRequest(
        params={
            "m_s": 300.0, "m_u": 35.0, "k_s": 25_000.0, "c": 2_050.0,
            "k_t": 200_000.0, "MR": 0.85, "c_t": 0.0,
        },
        profile={"profile_type": "step", "amplitude": 0.05, "frequency": 2.0, "duration": 5.0},
        max_travel=0.08,
    )


def _run(stub, monkeypatch):
    monkeypatch.setattr(
        "suspensionlab.physics.quarter_car.run_quarter_car_analysis", _model
    )
    monkeypatch.setattr(scipy.optimize, "minimize", lambda *a, **k: stub)
    return asyncio.run(optimize_routes.auto_tune_suspension(_request(), user=None, gate=None))


def test_a_stopped_search_is_not_a_success(monkeypatch):
    body = _run(_Stop(), monkeypatch)

    assert body["status"] == "budget_exhausted", body
    assert "optimal_ks" not in body, "an unconverged point must not be named optimal"
    assert "optimal_c" not in body
    assert "Converged in" not in body["message"], body["message"]
    assert "did not converge" in body["message"], body["message"]


def test_the_best_point_reached_is_still_reported_under_its_own_name(monkeypatch):
    body = _run(_Stop(), monkeypatch)

    assert body["best_evaluated_ks"] is not None
    assert body["best_evaluated_c"] is not None
    assert body["best_evaluated_cost"] is not None
    assert body["evaluations"] > 0
    assert body["metrics"]["static_sag_mm"] is not None


def test_a_converged_search_is_still_a_success(monkeypatch):
    converged = SimpleNamespace(
        success=True, fun=880.0, x=[28_000.0, 2_200.0], nit=12,
        message="CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL",
    )
    body = _run(converged, monkeypatch)

    assert body["status"] in ("converged", "constraint_limited"), body
    assert "failure_type" not in body, body
    # A converged run names its answer optimal; a flat synthetic model reports the point
    # it evaluated first, which is the caller's own start.
    assert body["status"] == "converged", body
    assert body["optimal_ks"] is not None and body["optimal_c"] is not None, body
