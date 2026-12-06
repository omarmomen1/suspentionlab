"""The FSAE 300 kg mass must not claim a published minimum-mass rule that does not exist.

The row was tagged PUBLISHED_REF with the note "FSAE rules: 300 kg minimum including
driver". Formula SAE states 300 kg as the mass of the vehicle in the impact-attenuator
functional requirement (Rules 2026, F.8.8.2: total mass of vehicle 300 kg, impact
velocity 7.0 m/s), not as a minimum car mass. A reader who trusts the tag would carry
300 kg away as a class rule.
"""
import pytest

from suspensionlab.apexsim.presets import fsae_preset, vehicle_presets
from suspensionlab.apexsim.truth_registry import Provenance


def test_the_300kg_mass_does_not_claim_a_published_rule():
    mass = fsae_preset().quantities["mass_kg"]
    assert mass.provenance is Provenance.ASSUMED_DEFAULT
    assert "minimum" not in (mass.source_ref or "").lower(), mass.source_ref


def test_the_note_says_what_300kg_actually_is():
    mass = fsae_preset().quantities["mass_kg"]
    note = (mass.source_ref or "").lower()
    assert "attenuator" in note
    assert "test mass" in note


def test_no_preset_quantity_cites_a_minimum_mass_rule():
    for preset_id, manifest in vehicle_presets().items():
        for name, quantity in manifest.quantities.items():
            if name != "mass_kg":
                continue
            assert "minimum" not in (quantity.source_ref or "").lower(), f"{preset_id}: {quantity.source_ref}"
