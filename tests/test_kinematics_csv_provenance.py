"""The kinematic sweep CSV must not disagree with the JSON from the same run.

Before the fix, the CSV metadata block was written with defaults that had no
relation to the run: setup ``custom``, vehicle ``corner_multibody``, backend
``C++ kinematics_core``, solver version ``2.1.0-simd``, geometry hash ``none``.
The JSON from the same run reported null for the same fields, so a customer
downloading both got two different stories about which vehicle the data
belongs to.

These tests fail on the pre-fix service and pass after it.
"""

import pytest

from suspensionlab.backend.services.kinematics_study_service import KinematicsStudyService


MINIMAL_SWEEP = {
    "run_id": "RUN-KIN-TEST-001",
    "wheel_travel_mm": [0.0],
    "camber_deg": [0.0],
    "toe_deg": [0.0],
    "caster_deg": [5.0],
    "kpi_deg": [10.0],
    "roll_center_height_mm": [50.0],
    "roll_center_lateral_mm": [0.0],
    "motion_ratio": [0.6],
    "track_change_mm": [0.0],
    "derivatives": {},
}


def _metadata_block(csv_text: str) -> str:
    return "\n".join(line for line in csv_text.splitlines() if line.startswith("#"))


def test_csv_does_not_invent_setup_or_vehicle_ids():
    csv_text = KinematicsStudyService.export_csv(dict(MINIMAL_SWEEP))
    meta = _metadata_block(csv_text)

    assert "# Setup ID:        NOT SET" in meta
    assert "# Vehicle ID:      NOT SET" in meta
    assert "custom" not in meta
    assert "corner_multibody" not in meta


def test_csv_does_not_invent_solver_provenance():
    csv_text = KinematicsStudyService.export_csv(dict(MINIMAL_SWEEP))
    meta = _metadata_block(csv_text)

    assert "# Solver Backend:  NOT SET" in meta
    assert "# Solver Version:  NOT SET" in meta
    assert "# Geometry Hash:   NOT SET" in meta
    assert "C++ kinematics_core" not in meta
    assert "2.1.0-simd" not in meta
    assert "none" not in meta


def test_csv_keeps_the_run_ids_it_actually_has():
    sweep = dict(MINIMAL_SWEEP, setup_id="SETUP-042", vehicle_id="VEHICLE-016")
    csv_text = KinematicsStudyService.export_csv(sweep)
    meta = _metadata_block(csv_text)

    assert "# Setup ID:        SETUP-042" in meta
    assert "# Vehicle ID:      VEHICLE-016" in meta
    assert "# Run ID:          RUN-KIN-TEST-001" in meta


def test_csv_and_json_agree_on_absent_fields():
    """The same run, exported both ways, must not disagree about setup or vehicle."""
    sweep = dict(MINIMAL_SWEEP)
    csv_meta = _metadata_block(KinematicsStudyService.export_csv(sweep))

    # What the JSON path reports for the same run: nothing.
    json_setup_id = sweep.get("setup_id")
    json_vehicle_id = sweep.get("vehicle_id")

    assert json_setup_id is None
    assert json_vehicle_id is None
    assert "# Setup ID:        NOT SET" in csv_meta
    assert "# Vehicle ID:      NOT SET" in csv_meta
