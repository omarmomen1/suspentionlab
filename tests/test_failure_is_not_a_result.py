"""A failure must not come back looking like a result.

Two paths in the app rendered a failure as a confident number.

1. physics/parameter_identification.py. When the Fisher information inverse threw, it
   invented a covariance, set every standard error to five percent of the parameter, and
   because five percent sits under the fifty percent identifiability threshold, EVERY
   parameter came back IDENTIFIABLE at exactly 5 percent standard error, with confidences
   built from that number and an overall state of IDENTIFIABLE. The worst case was
   rendered as the best.

2. physics/kinematics_sensitivity.py. A perturbation whose solver raised, or whose two
   sides both fell outside the safe envelope, produced a row of zeros. Zero is a
   measurement: it says this hardpoint has no effect on this metric. The optimiser then
   dropped the row for having a "tiny sensitivity", so a failure also silently removed a
   candidate from the ranking.

Both are fixed the same way: the absence of a number is reported as the absence of a
number, with the reason, and never as a number.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from suspensionlab.physics import kinematics_sensitivity as KS
from suspensionlab.physics.kinematics import DEFAULT_HARDPOINTS
from suspensionlab.physics.parameter_identification import (
    MR_PRIOR_CONFIDENCE,
    UNCOMPUTED_CONFIDENCE,
    IdentifiabilityState,
    identify_suspension_parameters,
    simulate_quarter_car_response,
)

#: The coefficient of the fallback this PR removed: five percent of each parameter's own value,
#: which sat under the fifty percent identifiability threshold and so made every parameter read as
#: identifiable. Named here as the record of the removed defect; the test asserts it is gone.
REMOVED_FIVE_PERCENT_FALLBACK = 0.05


# ─────────────────────────────────────────────────────────────────────────────
# 1. Parameter identification: a failed Fisher inverse is not 5 percent
# ─────────────────────────────────────────────────────────────────────────────

def _reference_run():
    """The reference digital twin's own calibration case (physics/digital_twin.py)."""
    t = np.linspace(0.0, 5.0, 500)
    road = np.where((t >= 1.0) & (t <= 1.2), 0.02, 0.0)
    y_true, _ = simulate_quarter_car_response(
        m_s=300.0, k_s=35000.0, c=2500.0, k_t=220000.0, MR=0.85, t_eval=t, road_input=road
    )
    telem = {"vert_g": y_true / 9.81, "time": t, "damper_fl": road * 1000.0}
    nominal = {"k_s": 35000.0, "c": 2500.0, "k_t": 220000.0, "MR": 0.85, "m_s": 300.0}
    return telem, nominal


def _break_fisher_inverse(monkeypatch):
    """The real trigger is a non-finite Jacobian; this is the same except branch."""

    def boom(_matrix):
        raise np.linalg.LinAlgError("Array must not contain infs or NaNs")

    monkeypatch.setattr(np.linalg, "inv", boom)


def test_a_failed_fisher_inverse_reports_no_standard_error(monkeypatch):
    telem, nominal = _reference_run()
    _break_fisher_inverse(monkeypatch)

    report = identify_suspension_parameters(telem, nominal_params=nominal)

    assert report.calibrated_parameters, "the calibration itself still ran"
    for param in report.calibrated_parameters:
        assert param.is_identifiable is False, f"{param.parameter_name} claimed identifiable"
        assert param.identifiability_state is not IdentifiabilityState.IDENTIFIABLE
        if param.identifiability_state is IdentifiabilityState.UNCERTAINTY_UNDETERMINED:
            assert param.confidence == UNCOMPUTED_CONFIDENCE
            # The Fisher-derived standard error was never computed, so there is none.
            assert math.isnan(param.std_error), f"{param.parameter_name} has an invented std error"
        else:
            # MR is the one parameter whose spread is a stated prior, not a Fisher SE: the
            # data say nothing about it, and the report already calls it UNIDENTIFIABLE.
            assert param.parameter_name == "MR"
            assert param.identifiability_state is IdentifiabilityState.UNIDENTIFIABLE
            # MR carries a stated prior spread and a stated 0.05 confidence; it is not a
            # Fisher result and it already says the data cannot identify it.
            assert param.confidence == MR_PRIOR_CONFIDENCE

    payload = report.to_dict()
    for param in payload["calibrated_parameters"]:
        assert param["identifiability_state"] != "IDENTIFIABLE"
        if param["identifiability_state"] == "UNCERTAINTY_UNDETERMINED":
            assert param["std_error"] is None
            assert param["ci_95_lower"] is None and param["ci_95_upper"] is None
            assert param["t_statistic"] is None

    assert payload["covariance_matrix"] == []
    assert report.identifiability_state is IdentifiabilityState.UNCERTAINTY_UNDETERMINED
    assert report.overall_confidence == UNCOMPUTED_CONFIDENCE
    assert "Uncertainty not computed" in report.evidence_summary
    assert report.validity_record is not None
    assert any("Fisher information inverse failed" in w for w in report.validity_record.warnings)


def test_the_five_percent_figure_is_gone(monkeypatch):
    """The specific invented number: 0.05 x each parameter, which passed the 50% test."""
    telem, nominal = _reference_run()
    _break_fisher_inverse(monkeypatch)
    report = identify_suspension_parameters(telem, nominal_params=nominal)
    payload = report.to_dict()
    for param in payload["calibrated_parameters"]:
        if param["identifiability_state"] == "UNCERTAINTY_UNDETERMINED":
            assert param["std_error"] is None, (
                "a standard error came back for a parameter whose uncertainty was never "
                "computed; if it is 5 percent of the value, the invented fallback is back"
            )
        if param["std_error"] is not None:
            # whatever is reported must not be the old 5 percent of the parameter value
            nominal = param["nominal_value"]
            assert not math.isclose(
                param["std_error"], REMOVED_FIVE_PERCENT_FALLBACK * abs(nominal), rel_tol=1e-6, abs_tol=1e-9
            )


def test_a_healthy_run_still_reports_standard_errors():
    """The fix must not turn every run into 'undetermined'."""
    telem, nominal = _reference_run()
    report = identify_suspension_parameters(telem, nominal_params=nominal)
    assert report.identifiability_state is not IdentifiabilityState.UNCERTAINTY_UNDETERMINED
    finite = [p for p in report.calibrated_parameters if math.isfinite(p.std_error)]
    assert finite, "a run with a good Jacobian must still report standard errors"


# ─────────────────────────────────────────────────────────────────────────────
# 2. Kinematics sensitivity: a failed perturbation is not a zero
# ─────────────────────────────────────────────────────────────────────────────

def _sensitivity(monkeypatch, failure_hardpoint="UWI_aft"):
    real = KS.evaluate_sweep_metrics

    def sometimes_fails(hp, **kwargs):
        if abs(float(hp[failure_hardpoint][1]) - float(DEFAULT_HARDPOINTS[failure_hardpoint][1])) > 1e-9:
            raise RuntimeError("solver divergence in the perturbation sweep")
        return real(hp, **kwargs)

    monkeypatch.setattr(KS, "evaluate_sweep_metrics", sometimes_fails)
    return KS.compute_hardpoint_sensitivity(
        DEFAULT_HARDPOINTS,
        target_hardpoints=["UWI_aft", "UWO"],
        axes=["Y"],
        step_size_mm=1.0,
        z_min_mm=-30.0,
        z_max_mm=30.0,
        n_steps=13,
    )


def test_a_failed_perturbation_is_null_not_zero(monkeypatch):
    out = _sensitivity(monkeypatch)
    failed_row = "UWI_aft_Y"
    computed_row = "UWO_Y"

    assert out["row_status"][failed_row]["status"] == "FAILED"
    assert "solver divergence" in out["row_status"][failed_row]["reason"]
    for metric, value in out["jacobian_matrix"][failed_row].items():
        assert value is None, f"{failed_row}/{metric} reported {value} instead of null"

    assert out["row_status"][computed_row]["status"] in {"COMPUTED", "FORWARD_ONE_SIDED", "BACKWARD_ONE_SIDED"}
    assert any(v is not None for v in out["jacobian_matrix"][computed_row].values())


def test_a_genuine_zero_stays_a_zero(monkeypatch):
    """A metric that does not move is a computed zero, and must stay distinguishable."""
    monkeypatch.setattr(
        KS,
        "evaluate_sweep_metrics",
        lambda hp, **kw: {k: 1.0 for k in KS.METRIC_UNITS},
    )
    out = KS.compute_hardpoint_sensitivity(
        DEFAULT_HARDPOINTS, target_hardpoints=["UWO"], axes=["Y"],
        step_size_mm=1.0, z_min_mm=-30.0, z_max_mm=30.0, n_steps=13,
    )
    row = out["jacobian_matrix"]["UWO_Y"]
    assert all(v == 0.0 for v in row.values()), "a flat response is a real zero"
    assert all(v is not None for v in row.values())


def test_the_optimiser_records_why_a_candidate_was_not_ranked(monkeypatch):
    real = KS.evaluate_sweep_metrics

    def sometimes_fails(hp, **kwargs):
        if abs(float(hp["UWI_aft"][1]) - float(DEFAULT_HARDPOINTS["UWI_aft"][1])) > 1e-9:
            raise RuntimeError("solver divergence in the perturbation sweep")
        return real(hp, **kwargs)

    monkeypatch.setattr(KS, "evaluate_sweep_metrics", sometimes_fails)
    out = KS.evaluate_engineering_question(
        DEFAULT_HARDPOINTS,
        custom_objective={"metric": "camber_gain_deg_per_100mm", "direction": "maximize"},
        custom_candidates=["UWI_aft", "UWO"],
    )
    reasons = {row["row_key"]: row for row in out["not_ranked"]}
    assert "UWI_aft_Y" in reasons
    assert "solver divergence" in reasons["UWI_aft_Y"]["reason"]


def test_a_report_that_computed_no_confidence_cannot_regain_one():
    """The zero has to survive every reader downstream, not just the branch that set it.

    The authority layer read `overall_confidence or max(0.10, holdout_r2)`, so a report that
    said its uncertainty was never computed came back with the holdout score floored at 0.10
    - a computed-looking number on a report that had just said it had none.
    """
    from suspensionlab.physics.ai_engineering_authority import confidence_for_report
    from suspensionlab.physics.parameter_identification import CalibrationReport

    uncomputed = CalibrationReport(
        overall_confidence=UNCOMPUTED_CONFIDENCE,
        holdout_r2=0.62,
        identifiability_state=IdentifiabilityState.UNCERTAINTY_UNDETERMINED,
    )
    assert confidence_for_report(uncomputed) == 0.0

    unidentifiable = CalibrationReport(
        overall_confidence=0.0,
        holdout_r2=0.62,
        identifiability_state=IdentifiabilityState.UNIDENTIFIABLE,
    )
    assert confidence_for_report(unidentifiable) == 0.0

    # The fallback stays for a report that never set the field at all: that is a different
    # thing from a report that says the number was not computed.
    never_set = CalibrationReport(overall_confidence=0.0, holdout_r2=0.62)
    assert confidence_for_report(never_set) == 0.62


def test_the_motion_ratio_spread_is_labelled_a_prior():
    """MR's spread is the SD of a stated prior, not a Fisher standard error.

    Averaging it into the twin's mean uncertainty let a prior widen a figure a reader takes
    as measurement noise, and it left MR looking like the one parameter that survived an
    inversion that had failed.
    """
    from suspensionlab.physics.digital_twin import create_digital_twin_from_calibration
    from suspensionlab.physics.parameter_identification import CalibrationReport, IdentifiedParameter

    mr = IdentifiedParameter(
        parameter_name="MR",
        nominal_value=0.85,
        calibrated_value=0.85,
        delta_pct=0.0,
        confidence=MR_PRIOR_CONFIDENCE,
        units="-",
        std_error=0.1732,
        ci_95_lower=0.85 - 1.96 * 0.1732,
        ci_95_upper=0.85 + 1.96 * 0.1732,
        t_statistic=0.0,
        is_identifiable=False,
        identifiability_state=IdentifiabilityState.UNIDENTIFIABLE,
    )
    report = CalibrationReport(calibrated_parameters=[mr], overall_confidence=0.0,
                               holdout_r2=0.62, total_telemetry_samples=400)
    twin = create_digital_twin_from_calibration(report, nominal_setup={"MR": 0.85})
    assert twin.calibration_result.parameter_uncertainties["MR"]["spread_kind"] == "prior"
    # 0.1732 / 0.85 is 20.4 percent; if it were averaged in, the twin's own uncertainty
    # would carry it. With only MR present and no Fisher spread, there is no mean at all.
    assert twin.uncertainty_pct is None
