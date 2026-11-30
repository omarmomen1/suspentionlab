"""Wave 22: weekend plan ranks only supplied evidence."""
import pytest
from pydantic import ValidationError

from suspensionlab.backend.services.prerace_brief import WeekendPlanRequest, build_weekend_plan


def _plan(**kw):
    return build_weekend_plan(WeekendPlanRequest(**kw))


def test_pick_and_trade_per_objective():
    p = _plan(outcomes=[
        {"setup": "A", "objective": "quali", "lap_s": 130.2, "n_laps": 3, "source": "LOGGED"},
        {"setup": "B", "objective": "quali", "lap_s": 130.5, "n_laps": 3},
        {"setup": "A", "objective": "race", "lap_s": 131.4, "n_laps": 20},
        {"setup": "B", "objective": "race", "lap_s": 131.1, "n_laps": 20}])["plan"]
    assert p["quali"]["pick"] == "A" and p["quali"]["pick_label"] == "LOGGED"
    assert p["race"]["pick"] == "B" and abs(p["race"]["setups"][1]["trade_vs_pick_s"] - 0.3) < 1e-9
    assert p["wet"]["status"] == "NO_DATA"


def test_cross_objective_table_only_when_both_supplied():
    out = _plan(outcomes=[{"setup": "A", "objective": "quali", "lap_s": 130.0, "n_laps": 1},
                          {"setup": "A", "objective": "race", "lap_s": 131.0, "n_laps": 1},
                          {"setup": "C", "objective": "quali", "lap_s": 129.9, "n_laps": 1}])
    assert [c["setup"] for c in out["same_setup_quali_vs_race"]] == ["A"]


def test_two_best_changes_per_garage_minute_ignores_slower_changes():
    out = _plan(outcomes=[], changes=[
        {"change": "ride height", "delta_lap_s": -0.10, "minutes": 5},
        {"change": "springs", "delta_lap_s": -0.30, "minutes": 60},
        {"change": "wing", "delta_lap_s": -0.08, "minutes": 2},
        {"change": "bad", "delta_lap_s": 0.2, "minutes": 1}])["two_changes_per_garage_minute"]
    assert [c["change"] for c in out] == ["wing", "ride height"]
    assert out[0]["gain_s_per_garage_minute"] == pytest.approx(0.04)


def test_validation():
    with pytest.raises(ValidationError):
        _plan(outcomes=[{"setup": "A", "objective": "sprint", "lap_s": 130, "n_laps": 1}])
    with pytest.raises(ValidationError):
        _plan(outcomes=[{"setup": "A", "objective": "quali", "lap_s": float("nan"), "n_laps": 1}])
    with pytest.raises(ValidationError):
        _plan(outcomes=[], changes=[{"change": "x", "delta_lap_s": -0.1, "minutes": 0}])
