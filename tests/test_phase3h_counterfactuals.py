"""
tests/test_phase3h_counterfactuals.py
=====================================
Test Suite 3 for Phase 3H: Counterfactual Decomposition & Contributor Classification.

Verifies:
  1. Diagnostic counterfactuals (CF_A to CF_F) evaluated with zero production tuning.
  2. Zero Aero Drag reduces Vx RMSE by > 2.0 m/s.
  3. Zero Grade reduces Vx RMSE by > 1.5 m/s.
  4. Zero Engine Torque increases Vx RMSE to > 7.5 m/s.
  5. Zero Rolling Resistance produces 0.0 m/s delta (proves inactive in FWD baseline).
  6. Multi-factor contributor classification:
       powertrain: PRIMARY CONTRIBUTOR
       aero drag: NOT SUPPORTED (attribution withdrawn 2026-12-14)
       road grade: PRIMARY CONTRIBUTOR
       rolling resistance: NOT SUPPORTED
  7. Prohibits attributing failure to a single cause.
"""

import json
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CF_JSON = PROJECT_ROOT / "data" / "phase3h_counterfactuals.json"
VALIDATION_STATUS_MD = PROJECT_ROOT / "docs" / "phase3h_validation_status.md"

# The 3.0 m/s bound is not moved. CF_F broke it at the same commit the baseline moved, so the failure
# message carries the ladder instead of the band moving to admit the new figure.
GRADE_BOUND_NOTE = (
    "The 3.0 m/s bound has deliberately not been moved. CF_F walked 2.8139 at 954be36a to 2.9421 at "
    "35cc0f7f to 3.0425 at 5eb86298 while the baseline moved 4.4821 -> 4.7081 across the five model "
    "corrections named in tests/test_phase3h_force_ledger.py, the last of which (5eb86298) replaced "
    "the open-loop corner-exit driver with a closed-loop one. This is a known failure, listed in "
    "tests/measured_data_worklist.json: do not widen the bound to clear it. See "
    "docs/phase3h_longitudinal_forensic_report.md section 1a."
)


@pytest.fixture
def cf_data():
    assert CF_JSON.exists(), "phase3h_counterfactuals.json must exist"
    with open(CF_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def test_counterfactual_artifacts_exist():
    """Verify counterfactual JSON and Markdown validation status exist."""
    assert CF_JSON.is_file()
    assert VALIDATION_STATUS_MD.is_file()
    assert VALIDATION_STATUS_MD.stat().st_size > 500


def test_counterfactual_cases_present(cf_data):
    """Verify all 6 required counterfactual cases are evaluated."""
    cfs = cf_data["counterfactuals"]
    expected_cfs = [
        "CF_A_Baseline",
        "CF_B1_MeasTorque_NominalGear",
        "CF_B2_MeasTorque_MeasuredGear",
        "CF_C_ZeroEngineTorque",
        "CF_D_ZeroAeroDrag",
        "CF_E_ZeroRollingResistance",
        "CF_F_ZeroGrade",
    ]
    for case in expected_cfs:
        assert case in cfs, f"Missing counterfactual: {case}"


def test_aero_drag_counterfactual_impact(cf_data):
    """Verify zero aero drag reduces RMSE by > 2.0 m/s."""
    cf_d = cf_data["counterfactuals"]["CF_D_ZeroAeroDrag"]
    delta_rmse = abs(cf_d["delta_rmse_vs_baseline_mps"])
    assert delta_rmse > 2.0
    assert cf_d["vx_rmse_mps"] < 2.5


def test_road_grade_counterfactual_impact(cf_data):
    """Verify zero grade reduces RMSE by > 1.5 m/s.

    The absolute "< 3.0 m/s" no longer holds: CF_F reads 3.0425 against the 4.7081 baseline. The
    bound stays where it is and this test stays red on purpose, with the drift named in the message
    below, because a bound that moves to follow the output is a retune and not a check.
    """
    cf_f = cf_data["counterfactuals"]["CF_F_ZeroGrade"]
    delta_rmse = abs(cf_f["delta_rmse_vs_baseline_mps"])
    assert delta_rmse > 1.5
    assert cf_f["vx_rmse_mps"] < 3.0, (
        f"CF_F zero-grade RMSE {cf_f['vx_rmse_mps']} m/s is not under the 3.0 m/s bound. "
        f"{GRADE_BOUND_NOTE}"
    )


def test_zero_engine_torque_counterfactual_impact(cf_data):
    """Verify zero engine torque exacerbates deceleration (RMSE > 7.5 m/s)."""
    cf_c = cf_data["counterfactuals"]["CF_C_ZeroEngineTorque"]
    assert cf_c["vx_rmse_mps"] > 7.5
    assert cf_c["exit_speed_error_mps"] > 12.0


def test_rolling_resistance_unsupported(cf_data):
    """Verify rolling resistance has 0.0 m/s effect in FWD baseline."""
    cf_e = cf_data["counterfactuals"]["CF_E_ZeroRollingResistance"]
    assert abs(cf_e["delta_rmse_vs_baseline_mps"]) < 1e-4


def test_multi_contributor_governance(cf_data):
    """Verify contributor taxonomy has multiple primary contributors and does not blame a single cause."""
    classifications = cf_data["contributors_classification"]
    assert classifications["powertrain_drive_torque"]["classification"] == "PRIMARY CONTRIBUTOR"
    # Withdrawn 2026-12-14: the drag force in this run is an assumed term with no citation and no test data
    # behind it. See docs/phase3h_validation_status.md section 5.
    assert classifications["aerodynamic_drag"]["classification"] == "NOT SUPPORTED"
    assert classifications["road_grade_gravity"]["classification"] == "PRIMARY CONTRIBUTOR"
    assert classifications["rolling_resistance"]["classification"] == "NOT SUPPORTED"
