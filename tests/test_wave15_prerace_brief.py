"""Wave 15: pre-race brief. Pure-service tests plus route auth."""
import math

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from suspensionlab.backend.api.main import app
from suspensionlab.backend.services.prerace_brief import PreRaceBriefRequest, build_brief


def _req(**kw):
    base = {
        "event": "Spa R3", "track": "Spa",
        "baseline": {"label": "FP1", "source": "LOGGED",
                     "setup": {"rear_ride_height": {"value": 42, "unit": "mm"}, "arb_front": {"value": 45000, "unit": "N/m"}},
                     "laps_s": [130.9, 131.0, 130.8, 131.1, 130.95]},
        "candidate": {"label": "FP2", "source": "LOGGED",
                      "setup": {"rear_ride_height": {"value": 38, "unit": "mm"}, "arb_front": {"value": 45000, "unit": "N/m"}},
                      "laps_s": [130.5, 130.6, 130.45, 130.55, 130.5]},
        "sensitivities": [],
    }
    base.update(kw)
    return PreRaceBriefRequest(**base)


def test_setup_sheet_marks_only_real_changes():
    rows = {r["parameter"]: r for r in build_brief(_req())["setup_sheet"]["rows"]}
    assert rows["rear_ride_height"]["changed"] and rows["rear_ride_height"]["delta"] == -4
    assert not rows["arb_front"]["changed"]


def test_comparison_faster_with_stated_rule():
    c = build_brief(_req())["session_comparison"]
    assert c["verdict"] == "FASTER" and c["mean_delta_s"] < 0 and "Welch" in c["rule"]


def test_comparison_within_noise():
    r = _req()
    r.candidate.laps_s = [130.9, 131.1, 130.8, 131.0, 131.0]
    assert build_brief(r)["session_comparison"]["verdict"] == "WITHIN_NOISE"


def test_too_few_laps_is_insufficient_not_a_guess():
    r = _req()
    r.candidate.laps_s = [130.5, 130.6]
    c = build_brief(r)["session_comparison"]
    assert c["verdict"] == "INSUFFICIENT_DATA" and c["mean_delta_s"] is None


def test_no_sensitivities_means_no_invented_recommendations():
    rec = build_brief(_req())["recommendations"]
    assert rec["do"] == [] and rec["change_first"] is None and "none are invented" in rec["reason_empty"]


def test_recommendation_confidence_levels_and_order():
    sens = [
        {"parameter": "a", "change": "x", "delta_lap_s": -0.10, "n_runs": 6, "std_s": 0.02, "source": "LOGGED"},
        {"parameter": "b", "change": "y", "delta_lap_s": -0.30, "n_runs": 3, "std_s": 0.1, "source": "PREDICTION"},
        {"parameter": "c", "change": "z", "delta_lap_s": -0.50, "n_runs": 2, "std_s": 0.4},
        {"parameter": "d", "change": "w", "delta_lap_s": -0.90},
        {"parameter": "e", "change": "v", "delta_lap_s": 0.2, "n_runs": 5, "std_s": 0.01},
    ]
    sens[3]["n_runs"] = 4
    rec = build_brief(_req(sensitivities=sens))["recommendations"]
    levels = {r["parameter"]: r["confidence"]["level"] for r in rec["do"]}
    assert levels == {"a": "HIGH", "b": "MEDIUM", "c": "LOW", "d": "INSUFFICIENT_DATA"}
    assert [r["parameter"] for r in rec["do"]] == ["a", "b", "c", "d"]
    assert rec["change_first"]["parameter"] == "a"
    assert [r["parameter"] for r in rec["avoid"]] == ["e"]


def test_label_prediction_unless_both_sessions_logged():
    assert build_brief(_req())["label"] == "LOGGED"
    r = _req()
    r.candidate.source = "PREDICTION"
    assert build_brief(r)["label"] == "PREDICTION"


def test_unit_mismatch_does_not_compute_delta():
    r = _req()
    r.candidate.setup["arb_front"].unit = "lb/in"
    row = [x for x in build_brief(r)["setup_sheet"]["rows"] if x["parameter"] == "arb_front"][0]
    assert row["delta"] is None and "unit mismatch" in row["note"]


def test_rejects_nan_and_bad_laps():
    with pytest.raises(ValidationError):
        _req(baseline={"label": "x", "laps_s": [float("nan")]})
    with pytest.raises(ValidationError):
        _req(baseline={"label": "x", "laps_s": [-1.0]})
    with pytest.raises(ValidationError):
        _req(baseline={"label": "x", "source": "GUESS"})


@pytest.mark.asyncio
async def test_route_requires_auth():
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        r = await c.post("/api/v1/prerace/brief", json={})
    assert r.status_code in (401, 403)
