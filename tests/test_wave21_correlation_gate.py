"""Wave 21: correlation gate decides PREDICTION vs CORRELATED from stated tolerances only."""
import pytest
from pydantic import ValidationError

from suspensionlab.backend.services.run_registry import (
    CorrelationGateRequest, RunRecordRequest, correlation_gate, seal_run)


def _req(sim=130.6, logged=130.9, rmse=1.2, unit="km/h", **kw):
    report = {"channels": {"speed": {"rmse": rmse, "unit": unit}}, "model_disclaimer": "single lap not sufficient"}
    return CorrelationGateRequest(run_id="R-1", logged_lap_id="L-1", sim_lap_time_s=sim,
                                  logged_lap_time_s=logged, correlation_report=report, **kw)


def test_within_both_tolerances_is_correlated():
    out = correlation_gate(_req())
    assert out["label"] == "CORRELATED" and out["reasons"] == [] and abs(out["achieved_s"] - 0.3) < 1e-9
    assert "not sufficient" in out["caveat"] and "1 logged lap" in out["scope"]


def test_lap_time_outside_tolerance_is_prediction():
    out = correlation_gate(_req(sim=129.5))
    assert out["label"] == "PREDICTION" and "lap time differs" in out["reasons"][0]


def test_speed_rmse_converted_from_ms_and_graded():
    ok = correlation_gate(_req(rmse=0.5, unit="m/s"))      # 1.8 km/h
    bad = correlation_gate(_req(rmse=0.6, unit="m/s"))     # 2.16 km/h
    assert ok["label"] == "CORRELATED" and bad["label"] == "PREDICTION"


def test_missing_or_unknown_speed_channel_refuses_to_label():
    assert correlation_gate(_req(unit="furlongs"))["label"] == "PREDICTION"
    r = CorrelationGateRequest(run_id="R", logged_lap_id="L", sim_lap_time_s=130, logged_lap_time_s=130,
                               correlation_report={"channels": {}})
    out = correlation_gate(r)
    assert out["label"] == "PREDICTION" and "cannot grade" in out["reasons"][0]


def test_gate_output_feeds_seal_and_controls_export():
    out = correlation_gate(_req())
    run = dict(run_id="R-1", created_at="2026-11-29T00:00:00Z", track={}, car={}, setup={}, models={},
               result={}, tire_data_source="PUBLISHED_REFERENCE", provenance=[])
    assert seal_run(RunRecordRequest(**run, correlation=out["correlation"]))["export_allowed_as_result"] is True
    bad = correlation_gate(_req(sim=129.0))
    assert seal_run(RunRecordRequest(**run, correlation=bad["correlation"]))["export_allowed_as_result"] is False


def test_rejects_nonsense_inputs():
    with pytest.raises(ValidationError):
        _req(sim=float("nan"))
    with pytest.raises(ValidationError):
        _req(sim=-1.0)
