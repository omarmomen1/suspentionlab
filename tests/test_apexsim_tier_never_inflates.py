"""A manifest of the owner's own numbers is not a published reference.

_tier used to end with PUBLISHED_REFERENCE, which a manifest made only of user-input and
derived quantities reached: nothing measured, nothing published, and a label claiming a
publication that does not exist. The fallback now reports MIXED_ASSUMED, the closest existing
tier that claims less, because user-supplied numbers are unverified rather than published.
"""

from __future__ import annotations

from suspensionlab.apexsim.truth_registry import (
    ConfidenceTier,
    Provenance,
    Quantity,
    SI_UNITS,
    VehicleTruthManifest,
)


def _manifest(provenance: Provenance, source_ref: str | None = "owner's own measurement") -> VehicleTruthManifest:
    quantities = {
        name: Quantity(value=1.0, unit=unit, provenance=provenance, source_ref=source_ref)
        for name, unit in SI_UNITS.items()
    }
    return VehicleTruthManifest(
        vehicle_id="veh-test",
        label="test car",
        tire_front_id="t-f",
        tire_rear_id="t-r",
        references={},
        quantities=quantities,
    )


def test_a_user_input_only_manifest_is_not_a_published_reference():
    tier = _manifest(Provenance.USER_INPUT).validate_manifest().confidence_tier
    assert tier is not ConfidenceTier.PUBLISHED_REFERENCE


def test_a_user_input_only_manifest_is_never_certified_measured():
    tier = _manifest(Provenance.USER_INPUT).validate_manifest().confidence_tier
    assert tier is not ConfidenceTier.CERTIFIED_MEASURED


def test_a_measured_manifest_still_certifies():
    tier = _manifest(Provenance.MEASURED).validate_manifest().confidence_tier
    assert tier is ConfidenceTier.CERTIFIED_MEASURED


def test_an_assumed_manifest_still_reports_mixed_assumed():
    tier = _manifest(Provenance.ASSUMED_DEFAULT).validate_manifest().confidence_tier
    assert tier is ConfidenceTier.MIXED_ASSUMED
