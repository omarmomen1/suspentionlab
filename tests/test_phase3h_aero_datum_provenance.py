"""The aero ride-height datum is a bare literal, and the run record now says what it is.

`DynamicVehicleParams.ref_ride_height_front_mm` (30.0 mm) and `_rear_mm` (55.0 mm) are the
static heights that every aero evaluation in Phase 3H adds its heave and pitch displacement to.
Nothing in the repository derives them, documents them or measures them for this car, and until
now the only thing that said so was a code comment.

The value is pinned here on purpose. It is not a fit to anything, so a test that would notice it
moving is the point of the label rather than a threshold that needs room around it.
"""
import json
from pathlib import Path

import pytest

from suspensionlab.physics.dynamic_lap_sim import DynamicVehicleParams

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_JSON = PROJECT_ROOT / "docs" / "phase3h_frozen_phase3g1_manifest.json"
LABELS = {"MEASURED", "DERIVED", "ASSUMED"}


def _datum() -> dict:
    assert MANIFEST_JSON.is_file()
    manifest = json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))
    datum = manifest.get("aero_ride_height_datum")
    assert datum is not None, "the run record carries no aero ride-height datum block"
    return datum


def test_the_run_record_labels_the_aero_datum():
    datum = _datum()
    assert datum["provenance"] in LABELS
    assert datum["provenance"] == "ASSUMED"
    assert datum["provenance_note"].strip()
    assert "dynamic_lap_sim.py:670-671" in datum["source"]


def test_the_recorded_datum_is_the_one_the_physics_uses():
    """The record carries the model's own datum, not a second copy that can drift from it.

    The value lives in `DynamicVehicleParams` and is compared against that, so a change to the
    model's datum shows up here as a disagreement rather than as a test that quietly agrees with
    whatever the producer wrote. Rake is not an independent number either: it is the difference
    between the two the record must compute for itself.
    """
    datum = _datum()
    params = DynamicVehicleParams()
    assert datum["front_mm"] == pytest.approx(params.ref_ride_height_front_mm)
    assert datum["rear_mm"] == pytest.approx(params.ref_ride_height_rear_mm)
    assert datum["rake_mm"] == pytest.approx(datum["rear_mm"] - datum["front_mm"])


def test_the_datum_is_recorded_as_assumed_because_nothing_sources_it():
    """What this record exists to say: the numbers are unsourced, and the record says so.

    The values themselves are pinned to the model by the test above. Asserting 30.0 and 55.0 here
    would assert the producer's output rather than the fact the disclosure is about.
    """
    datum = _datum()
    assert datum["provenance"] == "ASSUMED"
    assert datum["provenance"] in LABELS
    note = datum["provenance_note"].lower()
    assert "no setup sheet" in note or "class-typical" in note, note


def test_the_note_records_the_published_figures_and_which_axis_each_measures():
    """A disclosure that says nobody published anything is false, and reads as not having looked.

    VW publishes a hub-to-arch ride height for the GTI running gear (368 +/- 10 front, 370 +/- 10 rear,
    373/375 with DCC, unladen) and a minimum ground clearance at curb weight (128 mm for 2017, 129 mm
    for 2018). Neither is a front or rear floor-to-ground height, which VW does not publish for this
    car, and that is why the datum stays ASSUMED. The note has to carry both halves: what exists, and
    why it is not the axis the map uses.
    """
    note = _datum()["provenance_note"]
    low = note.lower()
    assert "128" in note and "129" in note, note
    assert "368" in note and "370" in note, note
    assert "hub centre to wheel-arch" in low, note
    assert "floor-to-ground" in low, note
    assert "does not publish" in low, note
    assert "no derivation, document or measured static ride height for this car exists" not in low, note
