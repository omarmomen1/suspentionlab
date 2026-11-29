"""Truth registry proofs: provenance ladder, SI units, determinism, no silent defaults."""

import math

import pytest

from suspensionlab.apexsim.truth_registry import (
    ConfidenceTier,
    ManifestValidation,
    MissingQuantityError,
    Provenance,
    Quantity,
    SI_UNITS,
    UnitError,
    VehicleTruthManifest,
    assumed_default,
    derived,
    measured,
    published,
)


def _manifest(provenance: Provenance, source="test-source") -> VehicleTruthManifest:
    quantities = {
        name: Quantity(value=1.0, unit=unit, provenance=provenance, source_ref=source)
        for name, unit in SI_UNITS.items()
    }
    return VehicleTruthManifest(
        vehicle_id="v-test",
        label="test vehicle",
        tire_front_id="t",
        tire_rear_id="t",
        quantities=quantities,
    )


def test_quantity_rejects_non_finite_and_negative_uncertainty():
    with pytest.raises(Exception):
        Quantity(value=math.nan, unit="kg", provenance=Provenance.MEASURED, source_ref="x")
    with pytest.raises(Exception):
        Quantity(value=1.0, unit="kg", provenance=Provenance.MEASURED, source_ref="x", uncertainty_rel=-0.1)


def test_wrong_unit_is_rejected_loudly():
    manifest = _manifest(Provenance.MEASURED)
    bad = dict(manifest.quantities)
    bad["mass_kg"] = Quantity(value=300.0, unit="g", provenance=Provenance.MEASURED, source_ref="x")
    broken = manifest.model_copy(update={"quantities": bad})
    with pytest.raises(UnitError):
        broken.validate_manifest()


def test_missing_quantity_is_reported_and_never_defaulted():
    manifest = _manifest(Provenance.MEASURED)
    partial = manifest.model_copy(
        update={"quantities": {k: v for k, v in manifest.quantities.items() if k != "cg_height_m"}}
    )
    validation = partial.validate_manifest()
    assert "cg_height_m" in validation.missing_quantities
    assert any("MISSING:cg_height_m" in w for w in validation.epistemic_warnings)
    assert validation.confidence_tier is ConfidenceTier.MIXED_ASSUMED
    with pytest.raises(MissingQuantityError):
        partial.require("cg_height_m")
    with pytest.raises(MissingQuantityError):
        partial.require_all()


def test_assumed_default_downgrades_the_tier_and_is_listed():
    manifest = _manifest(Provenance.MEASURED)
    quantities = dict(manifest.quantities)
    quantities["cg_height_m"] = assumed_default(0.3, "m", "no CG measurement available")
    mixed = manifest.model_copy(update={"quantities": quantities})
    validation = mixed.validate_manifest()
    assert validation.confidence_tier is ConfidenceTier.MIXED_ASSUMED
    assert validation.assumed_defaults == ["cg_height_m"]
    assert any("ASSUMED_DEFAULT:cg_height_m" in w for w in validation.epistemic_warnings)


def test_tiers_are_never_inflated():
    assert _manifest(Provenance.MEASURED).validate_manifest().confidence_tier is ConfidenceTier.CERTIFIED_MEASURED
    assert _manifest(Provenance.PUBLISHED_REF).validate_manifest().confidence_tier is ConfidenceTier.PUBLISHED_REFERENCE
    assert _manifest(Provenance.ASSUMED_DEFAULT).validate_manifest().confidence_tier is ConfidenceTier.MIXED_ASSUMED


def test_unsourced_measurement_cannot_be_certified():
    quantities = {
        name: Quantity(value=1.0, unit=unit, provenance=Provenance.MEASURED, source_ref=None)
        for name, unit in SI_UNITS.items()
    }
    manifest = VehicleTruthManifest(
        vehicle_id="v", label="l", tire_front_id="t", tire_rear_id="t", quantities=quantities
    )
    validation = manifest.validate_manifest()
    assert validation.confidence_tier is ConfidenceTier.MIXED_ASSUMED
    assert "mass_kg" in validation.unsourced_quantities


def test_run_hash_is_deterministic_and_sensitive():
    a = _manifest(Provenance.MEASURED)
    b = _manifest(Provenance.MEASURED)
    assert a.run_hash() == b.run_hash()
    assert a.run_hash() == a.validate_manifest().run_hash

    changed_value = dict(a.quantities)
    changed_value["mass_kg"] = measured(301.0, "kg", "test-source")
    assert a.model_copy(update={"quantities": changed_value}).run_hash() != a.run_hash()

    changed_provenance = dict(a.quantities)
    changed_provenance["mass_kg"] = published(1.0, "kg", "test-source")
    assert a.model_copy(update={"quantities": changed_provenance}).run_hash() != a.run_hash()


def test_overrides_do_not_mutate_the_original():
    manifest = _manifest(Provenance.MEASURED)
    original_hash = manifest.run_hash()
    updated = manifest.with_overrides({"mass_kg": measured(250.0, "kg", "new measurement")})
    assert updated.value("mass_kg") == 250.0
    assert manifest.run_hash() == original_hash
    with pytest.raises(UnitError):
        manifest.with_overrides({"mass_kg": measured(250.0, "g", "wrong unit")})
