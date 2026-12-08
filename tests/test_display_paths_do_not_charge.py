"""A display path must not spend a solver run.

Three of these are reached by a page that is already showing a result: the score badge on
the quarter-car page, the decision panel for a stored run, and the twin report. Each was
behind `solver_gate`, so each charged a trial run for work an earlier run had already paid
for, and refused on a spent budget exactly like a solve would.

Two checks here, because they fail differently. The dependency check catches the wiring
(the gate is a FastAPI dependency, so a handler can look innocent and still be charged
before it runs); the call check catches a handler that starts charging by itself.
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi.params import Depends as DependsParam

from suspensionlab.backend.api.routes.run_routes import run_decision
from suspensionlab.backend.api.routes.score_routes import (
    SubmitScoreRequest,
    get_percentile,
    submit_score,
)
from suspensionlab.backend.api.routes.twin_routes import twin_dyno_report
from suspensionlab.backend.services import trial_service

DISPLAY_ROUTES = {
    "submit_score": submit_score,
    "get_percentile": get_percentile,
    "run_decision": run_decision,
    "twin_dyno_report": twin_dyno_report,
}


def _dependencies(fn) -> set[str]:
    return {
        getattr(param.default.dependency, "__name__", "")
        for param in inspect.signature(fn).parameters.values()
        if isinstance(param.default, DependsParam) and param.default.dependency is not None
    }


@pytest.mark.parametrize("name", sorted(DISPLAY_ROUTES))
def test_no_display_route_depends_on_the_solver_gate_or_the_meter(name):
    deps = _dependencies(DISPLAY_ROUTES[name])

    assert "solver_gate" not in deps, f"{name} would spend a run before it runs"
    assert "inline_compute_guard" not in deps, f"{name} would consume the monthly meter"


async def test_scoring_a_completed_run_charges_nothing(monkeypatch):
    charged = {"assert": 0, "record": 0}

    async def fake_assert(*args, **kwargs):
        charged["assert"] += 1

    async def fake_record(*args, **kwargs):
        charged["record"] += 1

    monkeypatch.setattr(trial_service.TrialService, "assert_trial_access", fake_assert, raising=True)
    monkeypatch.setattr(trial_service.TrialService, "record_trial_usage", fake_record, raising=True)

    request = SubmitScoreRequest(
        vehicle_class="road",
        rms_body_accel_ms2=0.6,
        rms_tire_load_var_n=250.0,
        peak_susp_travel_mm=30.0,
        submit_to_fleet=False,
    )
    user = SimpleNamespace(user_id="4f2a9c11-0000-4000-8000-000000000002", plan="TRIAL")

    result = await submit_score(request, user=user, db=None)

    assert "score" in result
    assert result["submitted"] is False
    assert charged == {"assert": 0, "record": 0}, "scoring a stored run spent a trial run"
