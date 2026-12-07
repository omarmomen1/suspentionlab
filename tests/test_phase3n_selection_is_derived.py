"""
The phase3n case must select the setup its own ranking puts first.

These tests exist because the selection used to be a pasted string, so a payload could rank one
setup first and name another in the selected field, with a rationale that contradicted both.
"""
import pytest

from suspensionlab.backend.services.phase3n_case_service import Phase3NCaseService


SETUPS = ["SETUP-P3N-BASE", "SETUP-P3N-CAND-01", "SETUP-P3N-CAND-02", "SETUP-P3N-CAND-03"]


def _metrics(yaw_rmse: float, r2: float = 0.85) -> dict:
    return {
        "yaw_rate_rmse_radps": yaw_rmse,
        "yaw_rate_r2": r2,
        "lateral_accel_rmse_mps2": 4.30,
        "peak_lateral_accel_g": 0.88,
        "roll_rms_deg": 0.7,
        "peak_roll_angle_deg": 1.34,
        "peak_sideslip_deg": 2.21,
        "dynamic_jounce_travel_mm": 33.16,
    }


def _sim_results(rmse_by_setup: dict) -> dict:
    return {setup: {"metrics": _metrics(rmse)} for setup, rmse in rmse_by_setup.items()}


def _realistic() -> dict:
    # Shape of the fit-window result measured on master: RMSE falls as compliance rises.
    return _sim_results({
        "SETUP-P3N-BASE": 0.10153,
        "SETUP-P3N-CAND-01": 0.09342,
        "SETUP-P3N-CAND-02": 0.08772,
        "SETUP-P3N-CAND-03": 0.08284,
    })


def test_selection_equals_rank_one():
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_realistic())
    assert opt["selected_setup_id"] == opt["ranking"][0]["setup_id"]


def test_ranking_is_sorted_and_covers_every_setup():
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_realistic())
    ranked = [row["yaw_rate_rmse_radps"] for row in opt["ranking"]]
    assert ranked == sorted(ranked)
    assert [row["setup_id"] for row in opt["ranking"]][:1] == ["SETUP-P3N-CAND-03"]
    assert {row["setup_id"] for row in opt["ranking"]} == set(SETUPS)


def test_selection_follows_the_numbers_not_a_constant():
    # A different setup wins the fit window here. The selection must follow it.
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_sim_results({
        "SETUP-P3N-BASE": 0.10153,
        "SETUP-P3N-CAND-01": 0.07000,
        "SETUP-P3N-CAND-02": 0.08772,
        "SETUP-P3N-CAND-03": 0.08284,
    }))
    assert opt["selected_setup_id"] == "SETUP-P3N-CAND-01"
    assert opt["advancing_candidate"] == "SETUP-P3N-CAND-01"


def test_advancing_candidate_and_selected_are_the_same_value():
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_realistic())
    assert opt["advancing_candidate"] == opt["selected_setup_id"]


def test_selected_k_delta_matches_the_named_setup():
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_realistic())
    assert opt["selected_k_delta_rad_per_mps2"] == (
        Phase3NCaseService.K_DELTA_BY_SETUP[opt["selected_setup_id"]]
    )


def test_k_delta_map_covers_every_setup_the_ranking_can_produce():
    for setup in SETUPS:
        assert setup in Phase3NCaseService.K_DELTA_BY_SETUP
    assert Phase3NCaseService.K_DELTA_BY_SETUP["SETUP-P3N-BASE"] == Phase3NCaseService.CANDIDATE_BASE
    assert Phase3NCaseService.K_DELTA_BY_SETUP["SETUP-P3N-CAND-01"] == Phase3NCaseService.CANDIDATE_1
    assert Phase3NCaseService.K_DELTA_BY_SETUP["SETUP-P3N-CAND-02"] == Phase3NCaseService.CANDIDATE_2
    assert Phase3NCaseService.K_DELTA_BY_SETUP["SETUP-P3N-CAND-03"] == Phase3NCaseService.CANDIDATE_3


def test_historical_reference_is_kept_as_provenance_not_selection():
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_realistic())
    assert opt["historical_reference_setup_id"] == "SETUP-P3N-CAND-02"
    assert opt["historical_reference_k_delta_rad_per_mps2"] == 0.000451
    # It is a separate field: naming the provenance must not move the selection.
    assert opt["selected_setup_id"] == opt["ranking"][0]["setup_id"]


def test_rationale_states_the_measured_delta_for_the_selected_setup():
    opt = Phase3NCaseService.evaluate_tradeoffs_and_optimization(_realistic())
    rationale = opt["selection_rationale"]
    assert opt["selected_setup_id"] in rationale
    # 0.08284 against 0.10153 is -18.41%; the rationale must carry the computed number.
    assert "-18.41%" in rationale
    assert "ranks 1" in rationale


def test_reason_comes_from_the_validation_record():
    record = {
        "gate_verdict": "UNRESOLVED",
        "temporal_holdout": {
            "relative_delta_pct": -14.44,
            "margin_abs_radps": 0.001693,
            "status": "TEMPORAL_NONINFERIORITY_NOT_ESTABLISHED",
        },
        "cross_maneuver_holdout": {"relative_delta_pct": -13.28},
    }
    reason = Phase3NCaseService._compose_decision_reason("SETUP-P3N-CAND-03", record)
    assert "14.44%" in reason
    assert "13.28%" in reason
    assert "0.001693" in reason
    assert "TEMPORAL_NONINFERIORITY_NOT_ESTABLISHED" in reason
    assert "SETUP-P3N-CAND-03" in reason


def test_reason_names_no_other_setup_than_the_selected_one():
    record = {
        "gate_verdict": "UNRESOLVED",
        "temporal_holdout": {"relative_delta_pct": -14.44, "margin_abs_radps": 0.001693,
                             "status": "TEMPORAL_NONINFERIORITY_NOT_ESTABLISHED"},
        "cross_maneuver_holdout": {"relative_delta_pct": -13.28},
    }
    reason = Phase3NCaseService._compose_decision_reason("SETUP-P3N-CAND-03", record)
    assert "SETUP-P3N-CAND-02" not in reason


def test_reason_marks_the_interval_as_a_preregistered_constant():
    record = {
        "gate_verdict": "UNRESOLVED",
        "temporal_holdout": {"relative_delta_pct": -14.44, "margin_abs_radps": 0.001693,
                             "status": "TEMPORAL_NONINFERIORITY_NOT_ESTABLISHED"},
        "cross_maneuver_holdout": {"relative_delta_pct": -13.28},
    }
    reason = Phase3NCaseService._compose_decision_reason("SETUP-P3N-CAND-03", record)
    assert "pre-registered constant" in reason
    assert "not\nrecomputed" in reason.replace("  ", " ") or "not recomputed" in reason.replace("\n", " ")


def test_reason_without_a_validation_record_makes_no_holdout_claim():
    reason = Phase3NCaseService._compose_decision_reason("SETUP-P3N-CAND-03", None)
    assert "No blind validation record" in reason
    assert "EFFECT_UNRESOLVED" in reason
    assert "%" not in reason
