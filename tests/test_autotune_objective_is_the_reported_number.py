"""Auto-Tune must optimise the number the page reports, under limits that are bounds.

The route used to minimise the Wk-weighted RMS body acceleration *plus* a penalty of 500 per
metre of travel beyond the limit, and it reported the optimiser's own cost. A penalty term is
what let a run report success from all three starts while one of them landed 3.6x worse than
another: a constrained optimum sitting on two constraints at once is where L-BFGS-B stalls, and
the penalty is what it stalls on.

So the contract these cases hold the route to is the one that was ruled:

* the number that comes back is the number the model reports at the point that came back, with
  nothing added to it and nothing subtracted from it;
* a run that reports success improved that number from the starting setup;
* the travel limit is a bound on the search, so the point that comes back is inside it and the
  number is still the model's own;
* the answer is the best point across the starts, and the response names the start it came from;
* a run that does not converge still reports the best point it reached, under its own names,
  with the same number the page would show for that setup.

The model is replaced here by a surface with a known interior minimum and a travel limit that
bites, so these cases are about what the route does with a surface rather than about the
quarter-car solver's own numbers. No physics file, no preset and no golden number is touched.
"""

import asyncio

import scipy.optimize

from suspensionlab.backend.api.routes import optimize as optimize_routes
from suspensionlab.shared.models import OptimizeRequest

KS_BEST = 36_000.0
C_BEST = 4_000.0


class _Model:
    """A surface with one interior minimum, and travel that falls as the damper rises."""

    def __init__(self):
        self.points = []

    def __call__(self, params, profile):
        self.points.append((float(params.k_s), float(params.c)))
        rms = ((float(params.k_s) - KS_BEST) / KS_BEST) ** 2 + 0.5 * (
            (float(params.c) - C_BEST) / C_BEST
        ) ** 2
        travel = 0.02 + 0.03 * (40_000.0 / max(float(params.k_s), 1.0)) + 0.02 * (
          2_000.0 / max(float(params.c), 1.0)
        )
        return type("Result", (), {"rms_body_accel_wk": rms, "peak_susp_travel": travel})()

    def reported(self, ks, c):
        """The number the model reports at a point, as the page would show it."""
        params = type("Params", (), {"k_s": ks, "c": c})()
        return self(params, None).rms_body_accel_wk

    def travel(self, ks, c):
        params = type("Params", (), {"k_s": ks, "c": c})()
        return self(params, None).peak_susp_travel


def _request(**overrides) -> OptimizeRequest:
    payload = dict(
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
    payload.update(overrides)
    return OptimizeRequest(**payload)


def _run(monkeypatch, request=None, minimise=None):
    model = _Model()
    monkeypatch.setattr("suspensionlab.physics.quarter_car.run_quarter_car_analysis", model)
    if minimise is not None:
        monkeypatch.setattr("scipy.optimize.minimize", minimise)
    body = asyncio.run(
        optimize_routes.auto_tune_suspension(request or _request(), user=None, gate=None)
    )
    return body, model


def test_the_number_that_comes_back_is_the_one_the_model_reports(monkeypatch):
    body, model = _run(monkeypatch)

    assert body["status"] == "success", body
    assert body["reported_rms"] == model.reported(body["optimal_ks"], body["optimal_c"]), (
        "the route returned a number that is not the model's own at the point it returned: "
        f"{body['reported_rms']!r} against {model.reported(body['optimal_ks'], body['optimal_c'])!r}"
    )


def test_a_successful_run_improves_the_number_the_page_reports(monkeypatch):
    body, _ = _run(monkeypatch)

    assert body["status"] == "success", body
    assert body["improved"] is True, body
    assert body["reported_rms"] < body["start_rms"], (
        "a run reported success without improving the reported number: "
        f"{body['reported_rms']!r} from {body['start_rms']!r}"
    )


def test_the_answer_is_the_best_point_any_start_found(monkeypatch):
    body, model = _run(monkeypatch)

    best_of_starts = min(start["reported_rms"] for start in body["starts"])
    assert body["reported_rms"] <= best_of_starts, (
        "the reported answer is worse than a point one of the starts reached: "
        f"{body['reported_rms']!r} against {best_of_starts!r}"
    )
    assert body["best_start"] in {start["label"] for start in body["starts"]}
    assert len(body["starts"]) == 3, "three starts are run, and each one is reported"


def test_the_travel_limit_is_a_bound_and_not_a_penalty(monkeypatch):
    body, model = _run(monkeypatch)

    assert body["status"] == "success", body
    assert body["travel_within_limit"] is True, (
        f"the answer breaks the travel limit it was given: {body['peak_susp_travel']!r}"
    )
    assert body["peak_susp_travel"] <= body["travel_limit"]
    assert body["reported_rms"] == model.reported(body["optimal_ks"], body["optimal_c"]), (
        "the reported number carries something besides the model's own: a penalty term would "
        "inflate it exactly like this"
    )


def test_a_run_that_does_not_converge_still_reports_its_best_point(monkeypatch):
    class _Stopped:
        success = False
        nit = 300
        message = "STOP: TOTAL NO. OF ITERATIONS REACHED LIMIT."

        def __init__(self):
            self.fun = float("nan")

    def minimise(objective, x0, **kwargs):
        _Stopped.x = list(x0)
        _Stopped.fun = objective(x0)
        return _Stopped()

    body, model = _run(monkeypatch, minimise=minimise)

    assert body["status"] == "failed", body
    assert body["failure_type"] == "not_converged", body
    assert "optimal_ks" not in body, "a run that did not converge has no optimum to name"
    assert (body["best_ks_reached"], body["best_c_reached"]) in model.points, (
        "the best point named is not a point the model was asked about"
    )
    assert body["reported_rms"] == model.reported(
        body["best_ks_reached"], body["best_c_reached"]
    ), "the best point must carry the number the page would show for that setup"
    assert "without converging" in body["message"].lower(), body["message"]


def test_a_profile_longer_than_the_route_can_finish_is_refused_up_front(monkeypatch):
    """The refusal names the cap and the reason, and no solver work starts."""
    body, model = _run(
        monkeypatch,
        request=_request(
            profile={"profile_type": "step", "amplitude": 0.05, "frequency": 2.0, "duration": 60.0}
        ),
    )

    assert body["status"] == "failed", body
    assert body["failure_type"] == "profile_too_long", body
    assert f"{body['max_profile_duration_s']:g} s" in body["message"], body["message"]
    assert model.points == [], (
        "the profile was refused, so the model must not have been evaluated at all: "
        f"{len(model.points)} evaluations ran"
    )
