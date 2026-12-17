"""The provenance label must not claim a parameter set the coefficients are not.

The in-repo coefficients are a rounded road-tyre set of unrecorded origin: pCy1 1.30 against the
published 1.3507, pDy2 -0.10 against -0.18033, Fz0 4000 N against 4850 N. A label naming a
published standard set is a claim, and a missing citation would have been safer than a false one.
"""
from suspensionlab.physics.magic_formula import PacejkaMF52TireModel
from suspensionlab.physics.tire_model import TireModelMetadata


def _labels(meta):
    record = meta.to_dict()
    return record["source"], record["dataset_name"]


def test_neither_the_dataclass_nor_the_model_claims_a_published_set():
    for meta in (TireModelMetadata(), PacejkaMF52TireModel().metadata):
        source, dataset = _labels(meta)
        joined = f"{source} {dataset}".lower()
        assert "standard parameter set" not in joined, joined
        assert "standard reference benchmark" not in joined, joined
        assert "not recorded" in joined, joined


def test_the_default_coefficients_are_not_the_published_set_the_old_label_named():
    """The label was false by value as well as by wording, so relabelling alone must not hide it."""
    coeffs = PacejkaMF52TireModel().coeffs
    assert coeffs.Fz0 != 4850.0
    assert abs(coeffs.pCy1 - 1.3507) > 1e-6
    assert abs(coeffs.pDy2 + 0.18033) > 1e-6
