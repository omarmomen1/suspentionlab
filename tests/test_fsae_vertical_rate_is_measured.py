"""The FSAE tyre's vertical rate is a measurement, and the record says which one.

100.173 N/mm, measured on a Hoosier R25B 18x6.0-10 at 220 lb vertical load and 12 psi with 0 deg
camber and inclination: Ly et al., "Development of an Advanced Wear Simulation Model for a Racing
Slick Tire Under Dynamic Acceleration Loading", Machines 2025, 13(8), 635,
doi 10.3390/machines13080635. The expectation below is derived from that published figure rather
than quoted from the constant, so a change to one without the other fails here.
"""
import pytest

from suspensionlab.apexsim import tire_model

MEASURED_N_PER_MM = 100.173
DOI = "10.3390/machines13080635"


def _fsae() -> tire_model.TireModel:
    return tire_model.reference_tires()["ref-fsae-10in-slick"]


def test_the_fsae_set_carries_the_published_rate():
    assert _fsae().coefficients["VERTICAL_STIFFNESS"] == pytest.approx(
        MEASURED_N_PER_MM * 1000.0, rel=1e-12
    )


def test_the_rate_is_recorded_with_its_source_and_its_limit():
    record = _fsae().to_dict()["measured_coefficients"]
    assert "VERTICAL_STIFFNESS" in record, record
    entry = record["VERTICAL_STIFFNESS"]
    assert DOI in entry, entry
    # It is one tyre at one condition, and the record has to say so rather than imply a fit.
    assert "one tyre" in entry.lower() or "one condition" in entry.lower(), entry


def test_the_rest_of_the_set_is_still_declared_assumed():
    """A measured vertical rate must not be read as a measured coefficient set."""
    model = _fsae()
    assert set(model.to_dict()["measured_coefficients"]) == {"VERTICAL_STIFFNESS"}
    assert "assumed" in model.label.lower() or "assumed" in model.source_ref.lower(), model.source_ref


def test_no_other_reference_tyre_claims_a_measured_vertical_rate():
    for tire_id, model in tire_model.reference_tires().items():
        if tire_id == "ref-fsae-10in-slick":
            continue
        assert "VERTICAL_STIFFNESS" not in model.to_dict()["measured_coefficients"], tire_id


def test_the_contact_patch_follows_the_measured_rate():
    """The rate is load-bearing: the patch this tyre stands on is derived from it."""
    model = _fsae()
    softer = model.contact_patch(220.0 * 4.4482216152605)
    assert softer.length_m > 0.0 and softer.vertical_deflection_m > 0.0
    # A stiffer tyre of the same size stands on a shorter patch at the same load.
    stiffer = tire_model.TireModel(
        {**model.coefficients, "VERTICAL_STIFFNESS": 130_000.0},
        tire_id="test-stiffer",
        label=model.label,
        provenance=model.provenance,
        source_ref=model.source_ref,
    )
    assert stiffer.contact_patch(220.0 * 4.4482216152605).length_m < softer.length_m


def test_the_gt3_grip_figures_name_a_neighbour_and_not_a_fit():
    """No openly available measurement supports these numbers, and the record has to say so."""
    gt3 = tire_model.reference_tires()["ref-gt3-18in-slick"]
    grip = [a for a in gt3.assumptions if "friction" in a.lower()]
    assert grip, gt3.assumptions
    entry = grip[0]
    assert "1.55" in entry and "1.50" in entry, entry
    assert "10.3390/app9245328" in entry, entry
    assert "not a validation" in entry, entry
    # The set is still declared as an assumed baseline, not a measured one.
    assert "assumed" in gt3.label.lower(), gt3.label
