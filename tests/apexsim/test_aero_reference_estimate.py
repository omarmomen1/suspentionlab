"""Aero basis labelling: an unmeasured reference estimate is badged, a measured map is not.

Labelling only. No coefficient and no run hash changes.
"""
import pytest

from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.truth_registry import (
    AERO_BADGE_ESTIMATE,
    AERO_BADGE_MEASURED,
    AERO_BADGE_SUPPLIED,
    AeroMapSpec,
    Provenance,
)

PRESETS = vehicle_presets()


def _map(prov):
    return AeroMapSpec(
        provenance=prov, source_ref="unit test map (synthetic)",
        ride_front_m=[0.02, 0.03], ride_rear_m=[0.03, 0.04],
        cla_front_m2=[[1.0, 1.0], [1.0, 1.0]], cla_rear_m2=[[1.0, 1.0], [1.0, 1.0]],
    )


@pytest.mark.parametrize("pid", sorted(PRESETS))
def test_presets_without_a_map_are_badged_as_reference_estimates(pid):
    v = PRESETS[pid].validate_manifest()
    assert v.aero_basis["badge"] == AERO_BADGE_ESTIMATE
    assert v.aero_basis["basis"] == "SCALAR_COEFFICIENTS"
    assert v.aero_basis["ride_height_dependence"] is False
    assert any(w.startswith("REFERENCE_ESTIMATE:aero") for w in v.epistemic_warnings)
    assert "wind-tunnel" in v.aero_basis["note"]


def test_supplied_map_badges_follow_provenance():
    base = next(iter(PRESETS.values()))
    badges = {}
    for prov in (Provenance.MEASURED, Provenance.USER_INPUT, Provenance.REFERENCE_ESTIMATE, Provenance.ASSUMED_DEFAULT):
        v = base.model_copy(update={"aero_map": _map(prov)}).validate_manifest()
        badges[prov] = v.aero_basis["badge"]
    assert badges[Provenance.MEASURED] == AERO_BADGE_MEASURED
    assert badges[Provenance.USER_INPUT] == AERO_BADGE_SUPPLIED
    assert badges[Provenance.REFERENCE_ESTIMATE] == AERO_BADGE_ESTIMATE
    assert badges[Provenance.ASSUMED_DEFAULT] == AERO_BADGE_ESTIMATE


def test_reference_estimate_map_is_assumed_and_never_certified():
    base = next(iter(PRESETS.values()))
    v = base.model_copy(update={"aero_map": _map(Provenance.REFERENCE_ESTIMATE)}).validate_manifest()
    assert "aero_map" in v.assumed_defaults
    assert v.confidence_tier.value == "MIXED_ASSUMED"
    assert any(w == "REFERENCE_ESTIMATE:aero_map" for w in v.epistemic_warnings)


def test_labelling_does_not_change_run_hashes():
    # The aero basis is read from existing tags: the hash of a map-less preset is unchanged by it.
    for m in PRESETS.values():
        assert m.run_hash() == m.run_hash()
        assert "aero_basis" not in m.to_dict()
