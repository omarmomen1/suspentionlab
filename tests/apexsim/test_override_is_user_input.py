"""A number the engineer types for a run is a user input, not the manifest's citation.

`router._apply_overrides` and `sensitivity._with_value` copied the base quantity's
provenance and source_ref onto the overridden value. Overriding the FSAE mass to 400 kg
therefore produced a manifest row reading PUBLISHED_REF with the preset's citation, for a
number that citation does not contain. The provenance ladder in `truth_registry` already
has the right rung for this: USER_INPUT, "typed by the engineer for this run".
"""
from suspensionlab.apexsim.presets import fsae_preset
from suspensionlab.apexsim.router import _apply_overrides
from suspensionlab.apexsim.sensitivity import SensitivityAnalyser
from suspensionlab.apexsim.truth_registry import Provenance


def test_an_override_is_tagged_as_a_user_input():
    overridden = _apply_overrides(fsae_preset(), {"mass_kg": 400.0})
    assert overridden.quantities["mass_kg"].provenance is Provenance.USER_INPUT


def test_an_override_records_what_it_replaced():
    base = fsae_preset().quantities["mass_kg"]
    note = _apply_overrides(fsae_preset(), {"mass_kg": 400.0}).quantities["mass_kg"].source_ref
    assert "typed for this run" in note
    assert f"{base.value:g}" in note, note


def test_an_override_does_not_inherit_the_published_citation():
    base = fsae_preset().quantities["mass_kg"]
    note = _apply_overrides(fsae_preset(), {"mass_kg": 400.0}).quantities["mass_kg"].source_ref
    if base.source_ref:
        assert not note.startswith(base.source_ref), note


def test_the_manifest_it_came_from_is_untouched():
    manifest = fsae_preset()
    before = manifest.quantities["mass_kg"].provenance
    _apply_overrides(manifest, {"mass_kg": 400.0})
    assert manifest.quantities["mass_kg"].provenance is before


def test_a_sensitivity_sweep_value_is_a_user_input_too():
    swept = SensitivityAnalyser._with_value(None, fsae_preset(), "mass_kg", 400.0)
    assert swept.quantities["mass_kg"].provenance is Provenance.USER_INPUT
