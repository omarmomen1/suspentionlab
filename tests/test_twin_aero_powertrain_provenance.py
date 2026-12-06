"""The twin's aero and powertrain blocks are literals and must say so.

Both dicts were handed to the twin with no statement of where the numbers came
from, and they travel into whatever renders or exports it. They are class-typical
values, so they carry ASSUMED provenance and a note naming the measurement that
would replace them.
"""
from types import SimpleNamespace

from suspensionlab.physics.digital_twin import create_digital_twin_from_calibration


def test_the_aero_block_says_it_is_assumed():
    twin = create_digital_twin_from_calibration(SimpleNamespace())
    assert twin.aero_map["provenance"] == "ASSUMED"
    note = twin.aero_map["provenance_note"].lower()
    assert "coast-down" in note and "not measured" in note


def test_the_powertrain_block_says_it_is_assumed():
    twin = create_digital_twin_from_calibration(SimpleNamespace())
    assert twin.powertrain["provenance"] == "ASSUMED"
    note = twin.powertrain["provenance_note"].lower()
    assert "dyno" in note and "not measured" in note


def test_the_assumed_labels_change_no_number():
    twin = create_digital_twin_from_calibration(SimpleNamespace())
    assert twin.aero_map["reference_area_m2"] == 1.95
    assert twin.aero_map["cl_baseline"] == 1.85
    assert twin.aero_map["cd_baseline"] == 0.72
    assert twin.aero_map["aero_balance_f_pct"] == 42.5
    assert twin.powertrain["max_power_kw"] == 375.0
    assert twin.powertrain["max_torque_nm"] == 480.0
    assert twin.powertrain["drivetrain_efficiency"] == 0.94
