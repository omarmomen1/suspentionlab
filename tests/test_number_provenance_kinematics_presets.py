"""P2-5: kinematics presets must not be described as production-derived or validated.

None of the five preset geometries is a measured or CAD-sourced car, and the GT3
hardpoints were adjusted until the module's own benchmarks matched, so a
benchmark PASS on a preset says the geometry agrees with the targets it was
tuned to, not that it matches a real car.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "backend presets": ROOT / "src/suspensionlab/backend/api/routes/kinematics_routes.py",
    "study service": ROOT / "src/suspensionlab/backend/services/kinematics_study_service.py",
    "frontend catalog": ROOT / "frontend/app/kinematics/page.tsx",
}


def test_no_production_derived_claim():
    for name, path in FILES.items():
        text = path.read_text()
        assert "Production-derived GT3 racecar" not in text, f"{name} still claims production derivation"
        assert "Illustrative GT3-style" in text, f"{name} must call the preset illustrative"


def test_catalog_is_not_described_as_validated():
    text = FILES["backend presets"].read_text()
    assert "Return catalog of validated benchmark vehicle geometries" not in text
    assert "illustrative benchmark vehicle geometries" in text


def test_tuned_against_own_benchmarks_is_disclosed():
    text = FILES["backend presets"].read_text()
    assert "adjusted until this" in text and "cannot validate them" in text, (
        "the fit between the default hardpoints and the module's own benchmarks must be disclosed"
    )


def test_the_circular_check_names_its_targets():
    text = FILES["backend presets"].read_text()
    for target in ("1.85 Hz", "-1.25 deg", "-0.042 deg/mm"):
        assert target in text, f"the tuned-to benchmark target {target!r} must be named"
    assert "cannot fail for the reason a user would assume" in text
