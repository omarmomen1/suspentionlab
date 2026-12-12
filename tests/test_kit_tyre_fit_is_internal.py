"""The KIT fit is internal validation and has to stay that way.

The fit in `scripts/validation/reference/kit_205_55r17_fit.tir` is a derivative of CC BY-NC-SA
4.0 data (KIT inner-drum measurements, DOI 10.35097/p0rr2jc5wmf0drf8). The licence keeps it out
of the product, so these are the guards for the three things that would break that promise:
the credit line disappearing, a runtime code path starting to read the file, and the file being
packaged.

None of this says anything about how good the fit is. That is
`docs/validation/kit-tyre-fit.md`, which reports it against the dataset's own repeatability.
"""

from __future__ import annotations

import pathlib

import pytest

from suspensionlab.apexsim.tire_model import MFVersion, TireModel, parse_tir

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIT = ROOT / "scripts" / "validation" / "reference" / "kit_205_55r17_fit.tir"
REPORT = ROOT / "docs" / "validation" / "kit-tyre-fit.md"


def test_the_fit_carries_its_licence_and_its_scope():
    text = FIT.read_text(encoding="utf-8")
    assert "CC BY-NC-SA 4.0" in text
    assert "10.35097/p0rr2jc5wmf0drf8" in text
    assert "INTERNAL VALIDATION ONLY" in text
    assert "Not product data" in text
    # The attribution the dataset's own ATTRIBUTION file asks to be carried everywhere.
    assert "Bühler" in text and "Karlsruhe Institute of Technology" in text


def test_the_report_carries_the_same_licence():
    text = REPORT.read_text(encoding="utf-8")
    assert "CC BY-NC-SA 4.0" in text
    assert "10.35097/p0rr2jc5wmf0drf8" in text


def test_no_runtime_code_path_names_the_fit():
    """Nothing under src/ may mention the fit: that is what "never reaches the product" means."""
    stem = FIT.stem
    hits = []
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if stem in text or "kit_205_55r17" in text:
            hits.append(str(path.relative_to(ROOT)))
    assert hits == []


def test_the_fit_sits_outside_the_packaged_tree():
    """setuptools ships `suspensionlab*` only, so a file under scripts/ cannot be packaged."""
    relative = FIT.relative_to(ROOT)
    assert relative.parts[0] == "scripts"


def test_the_fit_is_a_complete_magic_formula_tyre():
    """A file nobody can load is not a validation artefact."""
    parsed = parse_tir(FIT.read_text(encoding="utf-8"), source_name=FIT.name)
    assert parsed.version is MFVersion.MF_52
    tire = TireModel.from_tir(FIT.read_text(encoding="utf-8"), tire_id="kit-fit-check")
    # Every coefficient the model needs is in the file rather than defaulted into place.
    assert set(tire.assumed_coefficients) <= {"RBX3"}
    # The file's own peak friction is the coefficient it carries, not a default.
    assert tire.mu_y(tire.fz0) == pytest.approx(tire.c("PDY1"))
