"""Auto-Tune must say when the start is already the answer, and when a bound decided it.

Two things a caller cannot work out from the numbers alone: a converged search that returned the
starting spring rate and damper has nothing to propose, and a point sitting on a hard bound is
not an interior optimum. Both are reported, with the constraint that set the answer named - and
the damper is reported as not identified by this objective rather than as a recommendation.

The model is synthetic; no solver option, bound or golden number is touched.
"""

import asyncio

import pytest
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
    # The damper printed is the one the statement describes: the middle of the interval this
    # objective cannot tell apart, not the optimiser's own return, which can sit outside it.
    damping = body["identification"]["damping_ratio"]
    lo, hi = damping["flat_region_ns_per_m"]
    assert lo <= body["optimal_c"] <= hi, (body["optimal_c"], lo, hi)
    assert body["optimal_c"] == damping["chosen_ns_per_m"]
    assert body["optimiser_ns_per_m"] == START_C
    assert body["optimal_c_is_chosen"] is (not damping["identified"])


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
    # The sag the response carries, computed from the request's own inputs with the closed form
    # the model documents: m_s g / (k_s MR^2), in millimetres, at the spring it reports.
    spring = body.get("optimal_ks", body.get("best_evaluated_ks", START_KS))
    expected_sag_mm = 300.0 * 9.81 / (spring * 0.85 ** 2) * 1000.0
    assert body["sag_mm"] == pytest.approx(expected_sag_mm, abs=1.0), (body["sag_mm"], expected_sag_mm)
    assert "not an optimum" in body["message"], body["message"]


# ─────────────────────────────────────────────────────────────────────────────
# The damper: a region the objective cannot tell apart, reported as a region
# ─────────────────────────────────────────────────────────────────────────────

def _damper_flat_model(p, profile):
    """Cost depends on the spring and not at all on the damper."""
    rms = 1.0 + 10.0 * ((p.k_s - 20_000.0) / 20_000.0) ** 2
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _damper_sharp_model(p, profile):
    """Cost has a single clear minimum in the damper."""
    rms = (
        1.0
        + 10.0 * ((p.k_s - 20_000.0) / 20_000.0) ** 2
        + 100.0 * ((p.c - 2_500.0) / 2_500.0) ** 2
    )
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _damper_flat_interior_model(p, profile):
    """Cost depends on the spring only, with its minimum inside the sag band."""
    rms = 1.0 + 10.0 * ((p.k_s - 28_000.0) / 28_000.0) ** 2
    return SimpleNamespace(rms_body_accel_wk=rms, peak_susp_travel=0.05)


def _stub_point(ks=20_000.0, c=2_500.0):
    return SimpleNamespace(
        success=True, fun=1.0, x=[ks, c], nit=3,
        message="CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL",
    )


def test_a_damper_the_objective_cannot_tell_apart_is_reported_as_a_region(monkeypatch):
    """The defect: the returned damper tracked the start because the objective was flat in
    it. The fix reports the flat interval instead of a point dressed as an optimum."""
    body = _run(_stub_point(), _damper_flat_model, monkeypatch)
    damping = body["identification"]["damping_ratio"]

    assert damping["identified"] is False, damping
    assert damping["flat_region_ns_per_m"] is not None, damping
    lo, hi = damping["flat_region_ns_per_m"]
    # Wide enough that the search could not have picked a point out of it: the reported
    # value is a choice inside the region, not an optimum. (The region is not the whole box:
    # the model's own damping floor and travel penalty still move the cost at the ends.)
    assert hi - lo > 0.3 * (20_000.0 - 500.0), f"region {lo}-{hi} is not the flat one"
    # The reported damper is a point inside the region, and it says so.
    assert lo <= damping["chosen_ns_per_m"] <= hi, damping
    assert "does not determine the damper" in damping["statement"]
    assert f"{lo:.0f}" in damping["statement"] and f"{hi:.0f}" in damping["statement"]


def test_a_damper_the_objective_separates_is_reported_as_identified(monkeypatch):
    body = _run(_stub_point(), _damper_sharp_model, monkeypatch)
    damping = body["identification"]["damping_ratio"]

    assert damping["identified"] is True, damping
    lo, hi = damping["flat_region_ns_per_m"]
    assert hi - lo < 0.2 * (20_000.0 - 500.0), f"region {lo}-{hi} is wider than a separated one"
    assert "separates dampers" in damping["statement"]


def test_a_region_that_is_one_value_says_so_instead_of_printing_a_range(monkeypatch):
    """A separated damper is a point, and "2227 to 2227 Ns/m" reads as a range."""
    body = _run(_stub_point(), _damper_sharp_model, monkeypatch)
    damping = body["identification"]["damping_ratio"]
    lo, hi = damping["flat_region_ns_per_m"]

    assert lo == hi, damping
    assert f"{lo:.0f} to {hi:.0f}" not in damping["statement"], damping["statement"]
    assert "single value" in damping["statement"], damping["statement"]
    assert f"{lo:.0f}" in damping["statement"], damping["statement"]
    assert f"{body['damper_reported_ns_per_m']:.0f}" in damping["statement"], damping["statement"]


def test_the_printed_damper_has_one_field_on_every_status(monkeypatch):
    """optimal_c exists only on a converged run and best_evaluated_c only on a stopped one,
    because #456 pinned that an unconverged point is not named optimal. A sentence that names
    either is true on one path; damper_reported_ns_per_m is true on all of them."""
    converged = _run(_stub_point(ks=28_000.0, c=2_200.0), _damper_flat_interior_model, monkeypatch)
    limited = _run(_stub_point(ks=20_000.0, c=2_400.0), _soft_model, monkeypatch)
    stopped = _run(
        SimpleNamespace(success=False, fun=900.0, x=[35_100.0, 2_520.0], nit=60,
                        message="STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."),
        _flat_model, monkeypatch,
    )

    for body, status in ((converged, "converged"), (limited, "constraint_limited"), (stopped, "budget_exhausted")):
        assert body["status"] == status, (status, body["status"])
        assert body["damper_reported_ns_per_m"] is not None, (status, body)
        damping = body["identification"]["damping_ratio"]
        assert damping["chosen_ns_per_m"] == body["damper_reported_ns_per_m"], status
        assert f"{body['damper_reported_ns_per_m']:.0f}" in damping["statement"], (status, damping["statement"])
        lo, hi = damping["flat_region_ns_per_m"]
        assert lo <= body["damper_reported_ns_per_m"] <= hi, (status, body["damper_reported_ns_per_m"], lo, hi)
        # The optimiser's own return has one name, on every status.
        assert body["optimiser_ns_per_m"] is not None, status


def test_optimal_c_stays_converged_only_and_the_partial_point_keeps_its_own_name(monkeypatch):
    """#456: a point from a search that did not converge is not named optimal. The two names
    are two facts, not two spellings of one number: optimal_c is an optimum, best_evaluated_c
    is where a stopped search got to, and damper_reported_ns_per_m is what the page prints."""
    limited = _run(_stub_point(ks=20_000.0, c=2_400.0), _soft_model, monkeypatch)
    stopped = _run(
        SimpleNamespace(success=False, fun=900.0, x=[35_100.0, 2_520.0], nit=60,
                        message="STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."),
        _flat_model, monkeypatch,
    )
    for body in (limited, stopped):
        assert "optimal_c" not in body, body["status"]
        assert "optimal_ks" not in body, body["status"]
        assert body["best_evaluated_c"] is not None, body["status"]
        assert body["best_evaluated_c"] == body["damper_reported_ns_per_m"], body["status"]


def test_the_numbers_belong_to_the_damper_the_page_prints(monkeypatch):
    """One panel, one damper: zeta must be the printed damper's zeta, not the optimiser's.

    The model here is flat in the damper, so the search's return and the printed midpoint can be
    far apart. Zeta is a function of the damper, so it is the number that shows which point the
    panel is describing.
    """
    stub = SimpleNamespace(
        success=True, fun=1.0, x=[28_000.0, 1_200.0], nit=1,
        message="CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL",
    )
    body = _run(stub, _damper_flat_interior_model, monkeypatch)

    printed = body["damper_reported_ns_per_m"]
    optimiser = body["optimiser_ns_per_m"]
    assert abs(printed - optimiser) > 1.0, (printed, optimiser)
    assert body["optimal_c"] == printed, body

    # Derive the expectation from the payload's own spring rate: a stubbed minimiser never
    # evaluates what it returns, so the point it reports is the one the seeding evaluated, and
    # hardcoding a spring rate here would assert on the test's shape rather than the product's.
    ks = body["optimal_ks"]

    def zeta(c):
        return round(optimize_routes.auto_tune_damping_ratio(c, ks, 300.0, 0.85), 4)

    assert body["zeta"] == zeta(printed), (body["zeta"], zeta(printed), zeta(optimiser))
    assert body["zeta"] != zeta(optimiser), "the panel still describes the optimiser's damper"


def test_the_spring_says_when_a_constraint_edge_set_it(monkeypatch):
    body = _run(_stub_point(ks=20_000.0, c=2_400.0), _soft_model, monkeypatch)
    spring = body["identification"]["spring_rate"]
    assert spring["at_constraint_edge"] is True, spring
    assert spring["constraint"] == "sag band soft edge", spring


def test_the_printed_damper_is_inside_the_printed_region_in_both_cases(monkeypatch):
    """The invariant the old statement broke: the number shown sits inside the interval shown."""
    for model in (_damper_flat_model, _damper_sharp_model):
        body = _run(_stub_point(), model, monkeypatch)
        damping = body["identification"]["damping_ratio"]
        lo, hi = damping["flat_region_ns_per_m"]

        printed = body["damper_reported_ns_per_m"]
        assert printed is not None, body
        assert lo <= printed <= hi, (model.__name__, printed, lo, hi)
        assert damping["chosen_ns_per_m"] == printed, (model.__name__, damping)
        # The sentence names the printed number, so it cannot describe a different one.
        assert f"{printed:.0f}" in damping["statement"], damping["statement"]
        assert f"{lo:.0f}" in damping["statement"] and f"{hi:.0f}" in damping["statement"]
