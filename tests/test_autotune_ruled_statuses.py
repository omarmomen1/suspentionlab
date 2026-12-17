"""Auto-Tune reports one of four statuses, decided by a binary test rather than a judgement.

The auditor's ruling: a bound is active when the point sits on it within 1e-6 relative; the
search counts as still improving when the best cost fell by more than 1e-3 over the final ten
evaluations. Active bound with flat improvement is ``constraint_limited``; a budget hit while
still improving is ``budget_exhausted``; no active bound with the optimality condition met is
``converged``; anything that raises is ``failed`` and carries no point.

The model is a synthetic surface, so what is asserted here is the route's status logic and the
payload it builds, not the physics.
"""

import asyncio
from types import SimpleNamespace

import numpy as np
import pytest

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest

KS_OPT, C_OPT = 28_000.0, 2_200.0


def _vertex(f, lo: float, hi: float) -> float:
    """Where a smooth surface's minimum actually is, found by sampling it.

    The expected optimum is computed from the model this test builds, not quoted from the
    constant the model was built around: a parabola fitted to five samples of the surface
    puts the vertex where the surface puts it. If the surface and the constant ever drift
    apart, this returns the surface's answer and the route is judged against that.
    """
    xs = np.linspace(lo, hi, 5)
    ys = [f(x) for x in xs]
    a, b, _ = np.polyfit(xs, ys, 2)
    return float(-b / (2.0 * a))


def _request(ks=25_000.0, c=2_050.0) -> OptimizeRequest:
    return OptimizeRequest(
        params={
            "m_s": 300.0, "m_u": 35.0, "k_s": ks, "c": c,
            "k_t": 200_000.0, "MR": 0.85, "c_t": 0.0,
        },
        profile={"profile_type": "step", "amplitude": 0.05, "frequency": 2.0, "duration": 5.0},
        max_travel=0.08,
    )


def _interior_model(p, profile):
    """A smooth surface whose optimum sits inside the sag band and above the floor."""
    rms = 1.0 + 10.0 * ((p.k_s - KS_OPT) / KS_OPT) ** 2 + 10.0 * ((p.c - C_OPT) / C_OPT) ** 2
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _soft_seeking_model(p, profile):
    """Wants a spring softer than the sag band allows, so the answer sits on the edge."""
    rms = 1.0 + 0.1 * ((p.k_s - 10_000.0) / 10_000.0) ** 2 + 0.1 * ((p.c - C_OPT) / C_OPT) ** 2
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _run(request, model, monkeypatch, budget=None):
    monkeypatch.setattr("suspensionlab.physics.quarter_car.run_quarter_car_analysis", model)
    if budget is not None:
        monkeypatch.setattr(optimize_routes, "AUTO_TUNE_EVALUATION_BUDGET", budget)
    return asyncio.run(
        optimize_routes.auto_tune_suspension(request, user=None, gate=None)
    )


def test_an_interior_optimum_is_converged(monkeypatch):
    body = _run(_request(), _interior_model, monkeypatch)

    assert body["status"] == "converged", body
    # The expected optimum is computed from the surface this test builds, by fitting a parabola
    # to five samples of it, rather than quoted from the constant the surface was built around.
    ks_probe = np.linspace(KS_OPT * 0.5, KS_OPT * 1.5, 5)
    ks_fit = np.polyfit(ks_probe, [_interior_model(SimpleNamespace(k_s=k, c=C_OPT), None).rms_body_accel_wk for k in ks_probe], 2)
    expected_ks = -ks_fit[1] / (2.0 * ks_fit[0])
    c_probe = np.linspace(C_OPT * 0.5, C_OPT * 1.5, 5)
    c_fit = np.polyfit(c_probe, [_interior_model(SimpleNamespace(k_s=KS_OPT, c=c), None).rms_body_accel_wk for c in c_probe], 2)
    expected_c = -c_fit[1] / (2.0 * c_fit[0])
    assert body["optimal_ks"] == pytest.approx(expected_ks, rel=2e-2), body["optimal_ks"]
    assert body["optimal_c"] == pytest.approx(expected_c, rel=2e-2), body["optimal_c"]
    assert body["active_constraints"] == [], body["active_constraints"]
    assert body["determined_parameters"] == [], body
    assert body["free_parameters"] == ["spring_rate", "damping_ratio"], body
    # RMS and buildability together, never RMS alone
    assert body["rms_body_accel_wk"] is not None
    assert body["sag_mm"] is not None
    assert body["zeta"] is not None


def test_a_point_on_the_sag_band_is_constraint_limited_not_a_failure(monkeypatch):
    body = _run(_request(ks=25_000.0), _soft_seeking_model, monkeypatch)

    assert body["status"] == "constraint_limited", body
    assert "failure_type" not in body, "a valid constrained answer is not a failure"
    assert body["constraint_limited"] is True
    assert body["determined_parameters"] == ["spring_rate"], body
    assert body["free_parameters"] == ["damping_ratio"], body
    assert body["active_constraints"][0]["parameter"] == "spring_rate"
    assert body["active_constraints"][0]["bound"] == "lower"
    # The sag the response should carry, computed from the request's own inputs with the
    # closed form the model documents: m_s g / (k_s MR^2), in millimetres.
    spring = body.get("optimal_ks", body.get("best_evaluated_ks"))
    expected_sag_mm = 300.0 * 9.81 / (spring * 0.85 ** 2) * 1000.0
    assert body["sag_mm"] == pytest.approx(expected_sag_mm, abs=1.0), (body["sag_mm"], expected_sag_mm)
    # The ruled wording: the spring is set by the band, the damper is not.
    assert "spring rate is set by the sag band" in body["constraint_limited_note"]
    assert "damper is not constrained by it" in body["constraint_limited_note"]
    # The damper's status is measured from the objective, not asserted, and whichever way it
    # comes out the sentence has to match it and the printed value has to sit inside the
    # interval the sentence names.
    damping = body["identification"]["damping_ratio"]
    lo, hi = damping["flat_region_ns_per_m"]
    printed = body.get("optimal_c", body.get("best_evaluated_c"))
    assert printed is not None and lo <= printed <= hi, (printed, lo, hi)
    if damping["identified"]:
        assert "separates dampers" in damping["statement"], damping["statement"]
    else:
        assert "does not determine the damper" in damping["statement"], damping["statement"]


def test_a_budget_hit_while_still_improving_is_budget_exhausted(monkeypatch):
    body = _run(_request(ks=25_000.0), _soft_seeking_model, monkeypatch, budget=4)

    assert body["status"] == "budget_exhausted", body
    assert body["failure_type"] == "not_converged"
    assert body["failure_reason"]["kind"] == "budget_exhausted"
    assert "optimal_ks" not in body, "a partial point is not an optimum"
    assert body["best_evaluated_ks"] is not None
    assert "best point evaluated, not an optimum" in body["message"]
    assert body["last_improvement"] > body["improvement_threshold"]


def test_a_model_failure_is_failed_and_carries_no_point(monkeypatch):
    def boom(p, profile):
        raise RuntimeError("forced solver failure")

    body = _run(_request(), boom, monkeypatch)

    assert body["status"] == "failed", body
    assert body["failure_type"] == "evaluation_failed"
    assert "forced solver failure" in body["message"]
    assert "best_evaluated_ks" not in body, "a run that never evaluated anything has no point"
    assert "optimal_ks" not in body
