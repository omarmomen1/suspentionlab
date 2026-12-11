"""The ride-height join applies pitch opposite to heave, and the run says so.

`pitch_theta` is declared + = nose up, and the aero ride-height join reads
`rh_f = ref_front + (heave - a_m*pitch)*1000` and `rh_r = ref_rear + (heave + b_m*pitch)*1000`
with the same combination used for the per-corner sprung displacements. A car under braking
pitches nose down and its front clearance falls; this join raises the front instead.

These tests pin the disclosure, not the fix. Nothing here changes the sign, a threshold, a
golden, a frozen file or a solver, and nothing here asserts what the corrected join should be.
The record states the direction, carries the measurement taken on the run's own parameters, and
carries the corrected-attitude what-if labelled as a what-if rather than as a result.
"""
import json
import math
from pathlib import Path

import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    BrakeActuatorMap,
    DynamicVehicleParams,
    EngineOverrunMap,
)
from scripts.run_phase3h_forensic import (
    build_attitude_join_record,
    measure_aero_floor,
    measure_attitude_join,
    measure_handling_model_dive,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEDGER_JSON = PROJECT_ROOT / "data" / "phase3h_longitudinal_ledger.json"
FORENSIC_MD = PROJECT_ROOT / "docs" / "phase3h_longitudinal_forensic_report.md"
SECTION_HEADING = "### 5. Attitude Join Disclosure"


def _audit_params():
    """The producer's own parameter set, so the probe is measured on the run's geometry."""
    p = DynamicVehicleParams(
        mass_kg=1530.0, sprung_mass_kg=1410.0, wheelbase_m=2.63, a_m=1.05, b_m=1.58,
        tw_f_m=1.54, tw_r_m=1.52, cg_height_m=0.52, cg_height_sprung_m=0.54,
        I_z=2250.0, I_x=550.0, I_y=2100.0, steer_ratio=13.5, drivetrain_layout="FWD",
        k_spring_front_nm=35_000.0, k_spring_rear_nm=40_000.0,
        c_damper_front_nsm=2_800.0, c_damper_rear_nsm=2_800.0,
        k_arb_front_nm=18_000.0, k_arb_rear_nm=12_000.0,
        wheel_radius_m=0.3198,
        anti_dive_front=0.20, anti_lift_rear=0.15, anti_squat_rear=0.15, anti_lift_front=0.10,
        brake_max_torque_nm=4800.0, brake_front_bias=0.62,
        steering_compliance_rad_per_mps2=0.000451,
        brake_actuator_map=BrakeActuatorMap(
            pressure_breakpoints_bar=[0.0, 15.0, 40.0, 80.0, 120.0],
            demand_breakpoints=[0.0, 0.18, 0.52, 1.00, 1.00],
            max_brake_torque_nm=4800.0,
        ),
        engine_overrun_map=EngineOverrunMap(is_enabled=True),
    )
    p.apply_tire_calibration(
        s_tire=1.16,
        version="golf_gti_phase3d_cal_v1",
        dataset="stanford_vw_golf_thunderhill_2023_11",
    )
    return p


def _record():
    return build_attitude_join_record(_audit_params())


# ---------------------------------------------------------------------------
# The record's shape: it is a disclosure and it says what it is not
# ---------------------------------------------------------------------------

def test_the_record_carries_the_measurement_the_witness_and_the_floor():
    record = _record()
    for key in ("note", "braking_probe", "independent_model", "aero_floor", "what_if_correcting_pitch"):
        assert key in record


def test_the_what_if_is_labelled_as_a_what_if_and_not_as_a_result():
    what_if = _record()["what_if_correcting_pitch"]
    assert what_if["label"] == "WHAT-IF, not a result of this run"
    assert "not an alternative number" in what_if["note"]


def test_the_record_asserts_no_corrected_join_and_no_corrected_number():
    record = _record()
    assert "does not change the sign" in record["note"]
    assert "does not assert what the corrected" in record["note"]
    assert not any("corrected_rmse" in key or "corrected_exit" in key for key in record)


# ---------------------------------------------------------------------------
# The measurement: which way the join moves the front under braking
# ---------------------------------------------------------------------------

def test_the_braking_probe_sinks_the_body_and_lifts_the_front_through_pitch():
    """The two contributions are the join's own terms, so they are checked against the join.

    Heave is the whole heave the record reports; pitch is -a_m * pitch * 1000, computed here from the
    run's own geometry and the pitch the probe measured. The direction is the record's own boolean,
    which is the claim: the body sinks and the front goes up anyway.
    """
    params = _audit_params()
    probe = measure_attitude_join(params)
    assert probe["heave_contribution_mm"] == pytest.approx(probe["heave_mm"])
    assert probe["pitch_contribution_mm"] == pytest.approx(
        -params.a_m * math.radians(probe["pitch_deg"]) * 1000.0
    )
    assert probe["front_ride_height_rises_while_the_body_sinks"] is True


def test_the_front_ride_height_handed_to_the_map_is_above_the_datum_under_braking():
    probe = measure_attitude_join(_audit_params())
    assert probe["front_rh_mm_handed_to_the_map"] > probe["front_datum_mm"]
    assert probe["front_rh_mm_handed_to_the_map"] == pytest.approx(probe["front_rh_mm_before_clamp"])


def test_the_probe_numbers_are_the_join_the_record_describes():
    params = _audit_params()
    probe = measure_attitude_join(params)
    expected = params.ref_ride_height_front_mm + (
        probe["heave_mm"] / 1000.0 - params.a_m * (probe["pitch_deg"] * 3.141592653589793 / 180.0)
    ) * 1000.0
    assert probe["front_rh_mm_handed_to_the_map"] == pytest.approx(expected, abs=1e-6)


def test_on_this_runs_geometry_the_join_drives_the_rear_onto_the_solver_clamp():
    """What the map was handed is the clamped value of what the join computed.

    That is the property, and it is stated with the record's own two numbers: the computed value is
    below the handed one, so the clamp is biting, and the record's own flag agrees.
    """
    probe = measure_attitude_join(_audit_params())
    handed = probe["rear_rh_mm_handed_to_the_map"]
    computed = probe["rear_rh_mm_before_clamp"]
    assert computed < handed, (computed, handed)
    assert probe["rear_ride_height_is_on_the_solver_clamp"] is True


def test_the_opposite_pitch_sign_would_lower_the_front_instead():
    """The same probe with the sign the record describes as missing, to show the join drives it."""
    params = _audit_params()
    probe = measure_attitude_join(params)
    pitch_rad = probe["pitch_deg"] * 3.141592653589793 / 180.0
    as_written = params.ref_ride_height_front_mm + (
        probe["heave_mm"] / 1000.0 - params.a_m * pitch_rad
    ) * 1000.0
    as_a_car_behaves = params.ref_ride_height_front_mm + (
        probe["heave_mm"] / 1000.0 + params.a_m * pitch_rad
    ) * 1000.0
    assert as_written == pytest.approx(probe["front_rh_mm_handed_to_the_map"], abs=1e-6)
    assert as_a_car_behaves < params.ref_ride_height_front_mm
    assert as_written > as_a_car_behaves


# ---------------------------------------------------------------------------
# The independent witness: the other model in the repo does not share the join
# ---------------------------------------------------------------------------

def test_the_handling_model_puts_the_load_on_the_front_and_dives():
    handling = measure_handling_model_dive()
    assert "unavailable" not in handling, handling.get("unavailable")
    assert handling["Fz_front_n"] > handling["Fz_rear_n"]
    assert handling["front_gains_load"] is True


# ---------------------------------------------------------------------------
# The aero floor: no valid behaviour below the declared domain, and the branch
# that would have some is never called
# ---------------------------------------------------------------------------

def test_the_declared_floor_is_above_the_solver_clamp():
    """The record's domain is the map's own, and the clamp it reports is the one that bit.

    The floor is read off the map object rather than typed in, and the solver floor is tied to the
    value the map was actually handed when the clamp was active, so the two records must agree.
    """
    params = _audit_params()
    floor = measure_aero_floor(params)
    probe = measure_attitude_join(params)
    assert floor["declared_domain_mm"]["min"] == pytest.approx(params.aero_map.rh_min_mm)
    assert floor["solver_floor_mm"] == pytest.approx(probe["rear_rh_mm_handed_to_the_map"])
    assert floor["solver_floor_is_below_the_declared_domain_floor"] is True


def test_the_run_never_calls_the_authored_nonlinear_branch_which_does_turn():
    floor = measure_aero_floor(_audit_params())
    assert floor["authored_ground_effect_branch_called_by_this_run"] is False
    assert floor["authored_branch_dcl_dfront_turns_at_mm"] is not None, (
        "the authored branch must turn inside the range the producer sweeps"
    )


def test_the_floor_note_says_the_linearisation_has_no_behaviour_below_the_domain():
    floor = measure_aero_floor(_audit_params())
    assert "no behaviour of its own there" in floor["note"]


# ---------------------------------------------------------------------------
# The artifacts a reader actually opens carry the record
# ---------------------------------------------------------------------------

def test_the_run_ledger_carries_the_attitude_join_record():
    assert LEDGER_JSON.exists(), f"missing run artifact {LEDGER_JSON}"
    ledger = json.loads(LEDGER_JSON.read_text(encoding="utf-8"))
    assert "attitude_join" in ledger
    probe = ledger["attitude_join"]["braking_probe"]
    assert probe["front_ride_height_rises_while_the_body_sinks"] is True
    assert ledger["attitude_join"]["what_if_correcting_pitch"]["label"] == (
        "WHAT-IF, not a result of this run"
    )


def test_the_forensic_report_carries_the_disclosure_section():
    assert FORENSIC_MD.exists(), f"missing run artifact {FORENSIC_MD}"
    text = FORENSIC_MD.read_text(encoding="utf-8")
    assert SECTION_HEADING in text, (
        f"{FORENSIC_MD} has no disclosure section; regenerate it with "
        "`python scripts/run_phase3h_forensic.py` before running this test"
    )
    section = text.split(SECTION_HEADING, 1)[1]
    assert "opposite sign to heave" in section
    assert "What-if, not a result" in section
    assert "does not share this join" in section
