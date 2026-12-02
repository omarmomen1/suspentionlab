"""VALIDATED is only shown when measured data backs it.

A model-check score is not measured data. These tests pin the two places that used to
derive VALIDATED from something else: a simulation run's model-check score, and a stored
correlation-engine state on a KPI.
"""
import types

from suspensionlab.backend.api.routes.question_routes import gate_kpi_validation_state
from suspensionlab.backend.api.routes.run_routes import run_validation_status


def _run(**kwargs):
    base = {"model_validity": None, "result": {}, "telemetry_ref": None}
    base.update(kwargs)
    return types.SimpleNamespace(**base)


def test_model_check_score_alone_is_not_validated():
    # 96/100 model checks, no telemetry behind it: this used to read VALIDATED.
    assert run_validation_status(_run(model_validity={"score": 96.0, "tier": "VALIDATED"})) == "ESTIMATED"


def test_run_without_validity_report_is_unvalidated():
    assert run_validation_status(_run()) == "UNVALIDATED"


def test_run_with_measured_correlation_is_validated():
    assert run_validation_status(_run(result={"correlation_pct": 92.0})) == "VALIDATED"
    assert run_validation_status(_run(model_validity={"score": 96.0, "correlation_pct": 88.5})) == "VALIDATED"
    # a 0..1 coefficient is read as a percentage
    assert run_validation_status(_run(result={"correlation": 0.91})) == "VALIDATED"


def test_correlation_below_threshold_is_not_validated():
    assert run_validation_status(_run(model_validity={"score": 96.0}, result={"correlation_pct": 61.0})) == "ESTIMATED"


def test_kpi_state_needs_measured_correlation():
    assert gate_kpi_validation_state("VALIDATED", 92.0) == "VALIDATED"
    assert gate_kpi_validation_state("VALIDATED", 84.9) == "CORRELATED"
    assert gate_kpi_validation_state("VALIDATED", None) == "CORRELATED"
    assert gate_kpi_validation_state("CORRELATED", 92.0) == "CORRELATED"
    assert gate_kpi_validation_state(None, 92.0) == "CORRELATED"
