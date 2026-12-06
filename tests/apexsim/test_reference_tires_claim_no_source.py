"""The reference tires must not claim a source they do not have.

They were tagged PUBLISHED_REF while their own note said they are not a fit to any tire.
Pacejka supplies the coefficient STRUCTURE; the magnitudes are ours. A published tag on
numbers with no published source is the one kind of claim a buyer can check.
"""
import pytest

from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.truth_registry import Provenance


@pytest.mark.parametrize("tire_id", ["ref-fsae-10in-slick", "ref-gt3-18in-slick"])
def test_a_reference_tire_does_not_claim_to_be_published_data(tire_id):
    tire = reference_tires()[tire_id]
    assert tire.provenance is not Provenance.PUBLISHED_REF
    assert tire.provenance is Provenance.ASSUMED_DEFAULT


@pytest.mark.parametrize("tire_id", ["ref-fsae-10in-slick", "ref-gt3-18in-slick"])
def test_what_the_user_reads_does_not_call_it_published(tire_id):
    tire = reference_tires()[tire_id]
    text = f"{tire.label} {tire.source_ref}".lower()
    assert "published reference" not in text
    assert "published magnitude" not in text
    assert "not a fit" in text
