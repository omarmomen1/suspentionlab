"""
tests/test_aero_domain_docstrings_do_not_claim_validation.py
============================================================
The aero model's own docstrings must not claim a validation the disclosure denies.

docs/phase3h_aero_model_disclosure.md section 4, published with #633, says no output of the Phase 3H
run may be described as validated, certified or wind-tunnel-backed, and that no ride-height figure is
a statement that the model was inside a range where it is known to be right. The module beside it
said the opposite in two docstrings - "the validated 5D wind tunnel/CFD domain" and "the validated
wind tunnel domain (front RH >= 20mm)" - and a docstring is what a reader of the source or the
generated API docs actually sees, so the code contradicted the document published next to it.

The claim being guarded is a claim about the text, so the test reads the text: it asks the module
for its docstrings the way a reader would get them, and it grounds the prohibition in the disclosure
file rather than in a copied sentence, so a disclosure that changes its mind fails here too.
"""

import inspect
from pathlib import Path

from suspensionlab.physics import suspension_aero_coupling as aero

ROOT = Path(__file__).resolve().parents[1]
DISCLOSURE = ROOT / "docs" / "phase3h_aero_model_disclosure.md"

# The wording that was in the file before the fix, kept verbatim so the guard names what it is
# against instead of a general impression of the text.
CLAIMS = ("validated wind tunnel", "validated 5d wind tunnel")


def _docstrings():
    for cls_name, cls in inspect.getmembers(aero, inspect.isclass):
        if cls.__module__ != aero.__name__:
            continue
        for attr, member in inspect.getmembers(cls):
            doc = inspect.getdoc(member) or ""
            if doc:
                yield f"{cls_name}.{attr}", doc


def test_the_disclosure_still_forbids_the_claim():
    text = DISCLOSURE.read_text(encoding="utf-8")
    assert "wind-tunnel-backed" in text
    assert "No output of this run may" in text


def test_no_docstring_claims_a_validated_wind_tunnel_domain():
    offenders = [
        f"{name}: {doc[:160]}"
        for name, doc in _docstrings()
        if any(claim in doc.lower() for claim in CLAIMS)
    ]
    assert offenders == [], offenders


def test_both_bound_checks_point_at_the_disclosure():
    for cls in (aero.AeroGridMap5D, aero.MultidimensionalAeroMap):
        doc = inspect.getdoc(cls.check_bounds) or ""
        assert "phase3h_aero_model_disclosure" in doc, cls.__name__
