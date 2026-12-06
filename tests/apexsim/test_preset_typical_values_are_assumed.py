"""A "typical" value is an assumption about a class, not a published reference.

Seven preset rows were tagged PUBLISHED_REF while their own note said "typical published
..." - a note that names no document. A reader who trusts the tag believes a reference
exists for a 1.55 m FSAE wheelbase and a 1300 kg GT3 mass. Neither note can produce one,
so the honest tag is ASSUMED_DEFAULT, which the registry already treats as "a value we
supplied because nothing better existed" and surfaces in the epistemic warnings.
"""
import pytest

from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.truth_registry import Provenance

TYPICAL_ROWS = [
    ("preset-fsae-300kg", "wheelbase_m"),
    ("preset-fsae-300kg", "track_width_front_m"),
    ("preset-fsae-300kg", "track_width_rear_m"),
    ("preset-gt3-1300kg", "mass_kg"),
    ("preset-gt3-1300kg", "wheelbase_m"),
    ("preset-gt3-1300kg", "track_width_front_m"),
    ("preset-gt3-1300kg", "track_width_rear_m"),
]


@pytest.mark.parametrize("preset_id,name", TYPICAL_ROWS)
def test_a_typical_value_is_not_tagged_as_published(preset_id, name):
    quantity = vehicle_presets()[preset_id].quantities[name]
    assert quantity.provenance is Provenance.ASSUMED_DEFAULT


@pytest.mark.parametrize("preset_id,name", TYPICAL_ROWS)
def test_the_note_says_it_is_class_typical_and_unnamed(preset_id, name):
    note = (vehicle_presets()[preset_id].quantities[name].source_ref or "").lower()
    assert "class-typical" in note
    assert "no document names this car" in note


def test_no_published_row_carries_a_typical_note():
    for preset_id, manifest in vehicle_presets().items():
        for name, quantity in manifest.quantities.items():
            if quantity.provenance is not Provenance.PUBLISHED_REF:
                continue
            note = (quantity.source_ref or "").lower()
            assert "typical" not in note, f"{preset_id}:{name} claims a published reference and says typical"
