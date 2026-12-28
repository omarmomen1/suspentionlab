"""The run says what its aero model actually is: an assumed linearisation, not a measured map.

`MultidimensionalAeroMap` defaults to AFFINE, whose coefficients are dataclass literals at
`suspension_aero_coupling.py:312-332` with no citation and no table behind them. The declared
20 to 120 mm domain is checked only on the GRID_5D branch, which this run never calls, and the
static ride heights are class-typical defaults at `dynamic_lap_sim.py:670-671` that put the car
outside that domain anyway.

These tests pin the disclosure, not a fix. Nothing here changes a coefficient, a datum, a
threshold, a golden, a frozen file or a solver, and nothing here asserts what the aero model
ought to be. The record is read off the live params and the live map, the ride-height series is
what the map was handed, and the page states plainly what may not be claimed.
"""
import dataclasses

import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    BrakeActuatorMap,
    DynamicVehicleParams,
    EngineOverrunMap,
)
from suspensionlab.physics.suspension_aero_coupling import MultidimensionalAeroMap
from scripts.run_phase3h_forensic import (
    build_aero_model_record,
    render_aero_model_disclosure,
)

MINIMUM_CLEARANCE_2017_MM = 128.0   # VWoA 2017 sheet: lowest point unspecified


def _audit_params():
    """The producer's own parameter set, so the disclosure is read off the run's geometry."""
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


def _record(handed=None):
    return build_aero_model_record(_audit_params(), handed)


def _flat(text: str) -> str:
    """The page as a reader sees it: markdown line breaks are not sentence breaks."""
    return " ".join(text.split())


# ---------------------------------------------------------------------------
# There is no measured map, and the record says so
# ---------------------------------------------------------------------------

def test_the_record_says_the_model_is_an_assumed_linearisation_and_not_a_map():
    record = _record()
    assert record["model_type"] == "AFFINE"
    assert record["is_a_measured_map"] is False
    assert "linearisation" in record["what_runs"]
    assert record["sensitivity_provenance"]["citation"] is None
    assert record["sensitivity_provenance"]["measured_table"] is None
    assert record["sensitivity_provenance"]["any_caller_supplies_a_table"] is False


def test_the_sensitivities_are_the_live_maps_own_numbers():
    params = _audit_params()
    record = build_aero_model_record(params)
    aero = params.aero_map
    assert record["sensitivities"]["dcl_dfront_rh_per_mm"] == pytest.approx(aero.cl_rh_front_sens)
    assert record["sensitivities"]["dcl_drear_rh_per_mm"] == pytest.approx(aero.cl_rh_rear_sens)
    assert record["sensitivities"]["dcl_dpitch_per_deg"] == pytest.approx(aero.cl_pitch_sens)
    assert record["sensitivities"]["cl_base"] == pytest.approx(aero.cl_base)
    # The assumed slope this whole disclosure exists for, read off the dataclass rather than
    # remembered, so the test moves with the default instead of pinning a copy of it.
    default_slope = MultidimensionalAeroMap.__dataclass_fields__["cl_rh_front_sens"].default
    assert record["sensitivities"]["dcl_dfront_rh_per_mm"] == pytest.approx(default_slope)


# ---------------------------------------------------------------------------
# The declared domain is the map's own, and the running path does not enforce it
# ---------------------------------------------------------------------------

def test_the_declared_domain_is_the_maps_own_and_is_not_enforced_on_this_path():
    params = _audit_params()
    record = build_aero_model_record(params)
    assert record["declared_domain_mm"]["min"] == pytest.approx(params.aero_map.rh_min_mm)
    assert record["declared_domain_mm"]["max"] == pytest.approx(params.aero_map.rh_max_mm)
    assert record["declared_domain_mm"] == {"min": 20.0, "max": 120.0}
    assert record["declared_domain_enforced_on_this_path"] is False
    assert "check_bounds" in record["why_not_enforced"]


def test_the_floor_justification_is_our_own_numerical_experiment_and_the_ceiling_has_none():
    record = _record()
    justification = record["declared_floor_justification"]
    assert "physics_error_register.md:36" in justification
    assert "numerical simulation" in justification
    assert "No document in the repo justifies the 120 mm ceiling" in justification


# ---------------------------------------------------------------------------
# The datum is unsourced and sits below the manufacturer's lowest point
# ---------------------------------------------------------------------------

def test_the_static_datum_is_the_params_own_and_carries_no_source():
    params = _audit_params()
    record = build_aero_model_record(params)
    datum = record["static_datum_mm"]
    assert datum["front"] == pytest.approx(params.ref_ride_height_front_mm)
    assert datum["rear"] == pytest.approx(params.ref_ride_height_rear_mm)
    assert datum["is_class_typical"] is True
    assert datum["is_sourced"] is False
    assert "dynamic_lap_sim.py:670-671" in datum["where"]


def test_the_datum_is_recorded_as_below_the_manufacturers_lowest_point():
    record = _record()
    clear = record["manufacturer_clearance_mm"]
    datum = record["static_datum_mm"]
    assert clear["value"] == pytest.approx(MINIMUM_CLEARANCE_2017_MM)
    assert datum["front"] < clear["value"]
    assert datum["rear"] < clear["value"]
    assert record["datum_is_below_the_manufacturers_lowest_point"] is True
    # 128 mm is this car's figure, not another variant's, and the record says so.
    assert "2017" in clear["variant"]
    assert "Golf R" not in clear["other_variants_mm"]
    # The 2018 US GTI's 129 mm is the producer's own literal (run_phase3h_forensic.py:281), so copying
    # it here restates the producer rather than checking it against anything; the audit classified that
    # copy as a citation. What this test needs is that the record names the variant it took its figure
    # from, which needs no number.
    assert set(clear["other_variants_mm"]) == {"2018 US Golf GTI"}
    # The manual's hub-to-arch figures are a different axis and are recorded as such.
    note = clear["note"]
    assert "368" in note and "370" in note
    assert "hub centre to wheel-arch" in note
    assert "does not publish" in note
    assert "133" not in note
    # No arch-lip to underbody conversion is claimed.
    assert "no arch-lip-to-floor" in clear["note"] or "no published" in clear["note"]


# ---------------------------------------------------------------------------
# The measured block counts the samples it was handed, and nothing else
# ---------------------------------------------------------------------------

def test_the_measured_block_counts_the_series_it_was_handed():
    series = [(10.0, 40.0), (130.0, 60.0), (50.0, 55.0), (16.0, 45.0)]
    record = _record(series)
    measured = record["measured_this_run"]
    domain = record["declared_domain_mm"]
    floor, ceiling = domain["min"], domain["max"]
    below = [i for i, (front, _rear) in enumerate(series) if front < floor]
    above = [i for i, (front, _rear) in enumerate(series) if front > ceiling]
    assert measured["available"] is True
    assert measured["samples"] == len(series)
    assert measured["front_mm"]["min"] == pytest.approx(10.0)
    assert measured["front_mm"]["max"] == pytest.approx(130.0)
    assert measured["samples_below_declared_floor"] == len(below)
    assert measured["samples_above_declared_ceiling"] == len(above)
    assert measured["first_sample_outside_the_declared_domain"] == min(below + above)


def test_without_a_series_the_record_does_not_invent_a_measurement():
    measured = _record()["measured_this_run"]
    assert measured["available"] is False
    assert "samples" not in measured


# ---------------------------------------------------------------------------
# The page states what may not be claimed, and it moves no number
# ---------------------------------------------------------------------------

def test_the_page_says_the_model_is_not_validated_and_not_wind_tunnel_data():
    page = _flat(render_aero_model_disclosure(_record([(20.0, 40.0)])))
    assert "not a validated aero map" in page
    assert "not wind-tunnel or CFD data" in page
    assert "assumed sensitivities, not measurements" in page
    assert "no number in this report is a statement that the car was inside a validated range" in page


def test_the_page_carries_the_datum_the_domain_and_the_manufacturer_figure():
    page = _flat(render_aero_model_disclosure(_record()))
    assert "30.0 mm front and 55.0 mm rear" in page
    assert "20.0 to 120.0 mm" in page
    assert "128 mm" in page and "129 mm" in page
    assert "2017 US Golf GTI" in page
    assert "368 +/- 10 mm" in page and "370 +/- 10 mm" in page
    assert "hub centre to wheel-arch" in page
    assert "does not publish" in page
    assert "133 mm" not in page
    assert "Golf R" not in page
    assert "contradicted by the manufacturer" in page


def test_building_the_record_changes_nothing_about_the_run():
    params = _audit_params()
    before = dataclasses.asdict(params) if dataclasses.is_dataclass(params) else dict(vars(params))
    build_aero_model_record(params, [(15.0, 40.0)])
    after = dataclasses.asdict(params) if dataclasses.is_dataclass(params) else dict(vars(params))
    # The snapshot comparison is the check. Pinning 30.0, 55.0 and -0.015 here as well only copied
    # the defaults into a second place, which is how they go stale.
    assert before == after
