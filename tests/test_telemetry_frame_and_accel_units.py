"""A file's units and coordinate frame are read, not assumed.

Two defects this pins down:
  1. an acceleration column in m/s^2 was stored as if it were g (9.81x high);
  2. every parsed file was stamped "ISO 8855" whatever its axes were, so an
     SAE J670 export was labelled with a standard it contradicted.
"""
import math

import pytest

from suspensionlab.physics.telemetry_parser import (
    VehicleSessionMetadata,
    parse_telemetry_csv,
)

G = 9.80665


def _csv(header: str, rows: str, comments: str = "") -> str:
    return f"{comments}Time (s),{header}\n{rows}"


def test_accel_in_m_s2_is_converted_to_g():
    data = parse_telemetry_csv(_csv("Lat Accel (m/s^2)", "0.00,9.80665\n0.01,4.903325\n"))
    assert data["lat_g"][0] == pytest.approx(1.0)
    assert data["lat_g"][1] == pytest.approx(0.5)
    info = data["_channel_info"]["lat_g"]
    assert info.inferred_unit == "m/s^2"
    assert info.scale == pytest.approx(1.0 / G)


def test_accel_without_a_unit_is_stored_as_g_and_says_so():
    data = parse_telemetry_csv(_csv("Lat Accel", "0.00,0.5\n"))
    assert data["lat_g"][0] == pytest.approx(0.5)
    info = data["_channel_info"]["lat_g"]
    assert info.inferred_unit == "G"
    assert any("states no acceleration unit" in w for w in info.warnings)


def test_sae_file_is_converted_and_records_the_conversion():
    body = _csv("Lat Accel (g),Yaw Rate (deg/s)", "0.00,0.5,10.0\n",
                comments="# Vehicle: GT3\n# Coordinate system: SAE J670\n")
    data = parse_telemetry_csv(body)
    assert data["lat_g"][0] == pytest.approx(-0.5)
    assert data["yaw_rate"][0] == pytest.approx(-10.0)
    assert data["_audit_trail"]["coordinate_frame"]["stated"] == "SAE J670"
    assert "negated" in data["_audit_trail"]["coordinate_frame"]["conversion_applied"]


def test_file_that_states_no_frame_claims_no_standard():
    data = parse_telemetry_csv(_csv("Lat Accel (g)", "0.00,0.5\n"))
    assert data["_audit_trail"]["coordinate_frame"]["stated"] == "not stated by the file"
    assert data["_audit_trail"]["coordinate_frame"]["conversion_applied"] is None
    assert data["lat_g"][0] == pytest.approx(0.5)
    assert "ISO" not in data["_audit_trail"]["coordinate_frame"]["note"]


def test_iso_file_is_left_alone():
    body = _csv("Lat Accel (g)", "0.00,0.5\n", comments="# Coordinate system: ISO 8855\n")
    data = parse_telemetry_csv(body)
    assert data["_audit_trail"]["coordinate_frame"]["stated"] == "ISO 8855"
    assert data["_audit_trail"]["coordinate_frame"]["conversion_applied"] is None
    assert data["lat_g"][0] == pytest.approx(0.5)


def test_metadata_does_not_default_to_a_standard():
    assert "ISO" not in VehicleSessionMetadata().coordinate_convention
