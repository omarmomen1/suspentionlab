"""Every rate on CanonicalVehicleSpec says where it came from, the way a manifest row does.

The spec carried bare floats: 30000 N/m next to a measured figure looked the same, and nothing in
the object said that no spring, damper, motion ratio, anti-roll bar or tire rate here has been
measured on a car. The manifest already gives each quantity a unit, a provenance, a source and an
uncertainty; this is the same treatment for the spec's rates. No value changes.
"""
from __future__ import annotations

import dataclasses

import pytest

from suspensionlab.apexsim.presets import fsae_preset
from suspensionlab.apexsim.truth_registry import SI_UNITS, Provenance
from suspensionlab.physics.vehicle_presets import (
    ASSUMED_DEFAULT_PROVENANCE,
    CANONICAL_PRESETS,
    CanonicalVehicleSpec,
)

#: The fields that are rates a solver reads. A new one has to be covered or this list is wrong.
RATE_FIELDS = ("k_sf", "k_sr", "c_f", "c_r", "MR_f", "MR_r", "k_arb_f", "k_arb_r", "k_tf", "k_tr")


@pytest.fixture(params=sorted(CANONICAL_PRESETS))
def spec(request) -> CanonicalVehicleSpec:
    return CANONICAL_PRESETS[request.param]


def test_the_provenance_word_is_the_manifest_s_own():
    assert ASSUMED_DEFAULT_PROVENANCE == Provenance.ASSUMED_DEFAULT.value


def test_every_rate_field_on_the_spec_has_a_quantity(spec):
    described = spec.rate_quantities()

    assert set(described) == set(RATE_FIELDS)
    assert set(RATE_FIELDS) <= {f.name for f in dataclasses.fields(CanonicalVehicleSpec)}


def test_each_quantity_carries_the_value_the_spec_hands_the_solver(spec):
    for name, quantity in spec.rate_quantities().items():
        assert quantity.value == pytest.approx(getattr(spec, name))


def test_no_rate_on_the_spec_claims_to_be_measured(spec):
    for name, quantity in spec.rate_quantities().items():
        assert quantity.provenance == Provenance.ASSUMED_DEFAULT.value, name
        assert quantity.source_ref.strip(), f"{name} must say why it was assumed"


def test_the_units_are_the_units_the_manifest_uses_for_the_same_kind_of_quantity(spec):
    described = spec.rate_quantities()

    assert described["k_sf"].unit == SI_UNITS["spring_rate_front_n_per_m"]
    assert described["k_sr"].unit == SI_UNITS["spring_rate_rear_n_per_m"]
    assert described["c_f"].unit == SI_UNITS["damper_bump_front_n_s_per_m"]
    assert described["c_r"].unit == SI_UNITS["damper_bump_rear_n_s_per_m"]
    assert described["MR_f"].unit == "1"


def test_an_uncertainty_is_stated_only_where_the_manifest_states_one(spec):
    """Springs and dampers carry the manifest's own figures; the rest carry none.

    The figures are read from the manifest rather than retyped, so this checks the claim the source
    refs make: the spec's spring and damper uncertainties are the manifest's class-typical ones.
    """
    quantities = fsae_preset().quantities
    described = spec.rate_quantities()

    assert described["k_sf"].uncertainty_rel == pytest.approx(
        quantities["spring_rate_front_n_per_m"].uncertainty_rel
    )
    assert described["k_sr"].uncertainty_rel == pytest.approx(
        quantities["spring_rate_rear_n_per_m"].uncertainty_rel
    )
    assert described["c_f"].uncertainty_rel == pytest.approx(
        quantities["damper_bump_front_n_s_per_m"].uncertainty_rel
    )
    assert described["c_r"].uncertainty_rel == pytest.approx(
        quantities["damper_bump_rear_n_s_per_m"].uncertainty_rel
    )
    for name in ("MR_f", "MR_r", "k_arb_f", "k_arb_r", "k_tf", "k_tr"):
        assert described[name].uncertainty_rel is None, name


def test_a_caller_that_replaces_a_rate_gets_its_own_value_back():
    spec = CANONICAL_PRESETS["gt3_touring"]
    replaced = dataclasses.replace(spec, k_sf=123456.0)

    assert replaced.rate_quantities()["k_sf"].value == pytest.approx(123456.0)
    assert spec.rate_quantities()["k_sf"].value != pytest.approx(123456.0)


def test_the_quantity_is_frozen_and_named():
    spec = CANONICAL_PRESETS["compact_hatchback"]
    quantity = spec.rate_quantities()["k_sf"]

    with pytest.raises(dataclasses.FrozenInstanceError):
        quantity.value = 1.0
    assert quantity.source_ref in spec.rate_quantities()["k_sf"].source_ref
