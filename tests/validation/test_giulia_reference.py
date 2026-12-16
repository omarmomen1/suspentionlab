"""The Giulia reference comparison has to be re-runnable and honest.

These tests do not need the dataset: they check the manifest, the tyre mapping and the
arithmetic that produces the understeer gradient the pages quote.
"""
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GIULIA = ROOT / "scripts" / "validation" / "giulia"
G = 9.81


def _manifest():
    return json.loads((GIULIA / "manifest.json").read_text())


def _mapping():
    return json.loads((GIULIA / "tyre_mapping.json").read_text())


def test_every_file_is_pinned_by_size_and_sha256():
    files = _manifest()["files"]
    assert files, "the manifest lists no files"
    for entry in files:
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), entry["local"]
        assert entry["bytes"] > 0, entry["local"]
        assert entry["path"].startswith("Data/") or entry["path"] == "README.md", entry["path"]
        assert entry["used_by"], entry["local"]


def test_the_dataset_is_attributed_and_not_vendored():
    dataset = _manifest()["dataset"]
    assert "CC BY 4.0" in dataset["licence"]
    assert dataset["authors_repo"].startswith("https://github.com/")
    assert (GIULIA / ".gitignore").read_text().strip() == "data/"


def test_every_value_says_what_it_is_and_where_it_came_from():
    mapping = _mapping()
    allowed = {"measured", "estimated", "derived", "assumed"}
    for section in ("car", "tyre_set"):
        for name, entry in mapping[section].items():
            if not isinstance(entry, dict) or "value" not in entry:
                continue
            assert entry["kind"] in allowed, (section, name)
            assert entry["source"].strip(), (section, name)
    for name, entry in mapping["tyre_set"]["coefficients"].items():
        # The dataset README calls its own tyre model estimated; nothing may upgrade it.
        assert entry["kind"] == "estimated", name


def test_assumptions_name_the_pages_they_touch():
    for name, entry in _mapping()["assumed"].items():
        if name.startswith("_"):
            continue
        assert entry["kind"] == "assumed", name
        assert entry["pages"], name
        for page in entry["pages"]:
            assert page.startswith("/"), (name, page)


def _axle_stiffness(fz_axle, coef):
    """Two tyres, each at half the axle load. D is nonlinear, so this is not D(axle load)."""
    fz_wheel = fz_axle / 2.0
    D = coef["a1"] * fz_wheel * fz_wheel + coef["a2"] * fz_wheel
    return 2.0 * coef["B"] * coef["C"] * D


def test_the_page_number_is_what_the_published_tyre_set_gives():
    mp = _mapping()
    c = {k: v["value"] for k, v in mp["car"].items() if isinstance(v, dict) and "value" in v}
    coef = {k: v["value"] for k, v in mp["tyre_set"]["coefficients"].items()}
    m, a, b = c["mass_kg"], c["cg_to_front_axle_m"], c["cg_to_rear_axle_m"]
    L = a + b
    fz_f = m * G * b / L
    fz_r = m * G * a / L
    cf = _axle_stiffness(fz_f, coef)
    cr = _axle_stiffness(fz_r, coef)

    assert math.isclose(cf, 96912.0, rel_tol=0.01), cf
    assert math.isclose(cr, 87885.0, rel_tol=0.01), cr

    kus = m / L * (b / cf - a / cr) * G * 180.0 / math.pi
    # The /handling and /yaw-dynamics page text quotes 0.20 deg/g against 2.22 measured.
    assert math.isclose(kus, 0.197, abs_tol=0.01), kus
