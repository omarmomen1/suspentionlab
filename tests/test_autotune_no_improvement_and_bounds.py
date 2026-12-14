"""Auto-Tune must say when the start is already the answer, and when a bound decided it.

Two things a caller cannot work out from the numbers alone: a converged search that returned the
starting spring rate and damper has nothing to propose, and a point sitting on a hard bound is
not an interior optimum. Both are reported, with the constraint that set the answer named - and
the damper is reported as not identified by this objective rather than as a recommendation.

The model is synthetic; no solver option, bound or golden number is touched.
"""

import asyncio
from types import SimpleNamespace

import scipy.optimize

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest

START_KS = 25_000.0
START_C = 2_050.0


def _request() -> OptimizeRequest:
    return OptimizeRequest(
        params={
            "m_s": 300.0, "m_u": 35.0, "k_s": START_KS, "c": START_C,
            "k_t": 200_000.0, "MR": 0.85, "c_t": 0.0,
        },
        profile={"profile_type": "step", "amplitude": 0.05, "frequency": 2.0, "duration": 5.0},
        max_travel=0.08,
    )


def _flat_model(p, profile):
    """The start is the best point: cost rises away from it in both variables."""
    rms = 1.0 + 10.0 * ((p.k_s - START_KS) / START_KS) ** 2 + 10.0 * ((p.c - START_C) / START_C) ** 2
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _soft_model(p, profile):
    rms = 1.0 + 0.1 * ((p.k_s - 10_000.0) / 10_000.0) ** 2 + 0.1 * ((p.c - 2_200.0) / 2_200.0) ** 2
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _run(stub, model, monkeypatch):
    monkeypatch.setattr("suspensionlab.physics.quarter_car.run_quarter_car_analysis", model)
    monkeypatch.setattr(scipy.optimize, "minimize", lambda *a, **k: stub)
    return asyncio.run(optimize_routes.auto_tune_suspension(_request(), user=None, gate=None))


def test_a_start_that_is_already_optimal_is_reported_as_no_improvement(monkeypatch):
    stub = SimpleNamespace(
        success=True, fun=1.0, x=[START_KS, START_C], nit=1,
        message="CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL",
    )
    body = _run(stub, _flat_model, monkeypatch)

    assert body["status"] == "converged", body
    assert body["no_improvement"] is True, body
    assert "No improvement proposed" in body["message"], body["message"]
    assert body["optimal_ks"] == START_KS
    assert body["optimal_c"] == START_C


def test_a_point_on_the_sag_band_names_the_constraint_and_the_free_parameter(monkeypatch):
    stub = SimpleNamespace(
        success=True, fun=1.0, x=[20_000.0, 2_400.0], nit=4,
        message="CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL",
    )
    body = _run(stub, _soft_model, monkeypatch)

    assert body["status"] == "constraint_limited", body
    assert body["bound_hits"] == {"k_s": "lower"}, body["bound_hits"]
    assert body["determined_parameters"] == ["spring_rate"], body
    assert body["free_parameters"] == ["damping_ratio"], body
    assert body["sag_mm"] == 200.0
    assert "not an optimum" in body["message"], body["message"]
