"""P2-13: one ISO 2631-1 Annex C table, the standard's own.

The repository carried four tables for the same question with different cut
points, so the same run read differently on different surfaces. The table is now
in src/suspensionlab/physics/comfort_bands.py and every surface uses it.

ISO 2631-1:1997 Annex C (Table C.1) reactions, Wk-weighted RMS:
  <0.315 not uncomfortable; 0.315-0.63 a little; 0.5-1.0 fairly;
  0.8-1.6 uncomfortable; 1.25-2.5 very; >2.0 extremely.
The ranges overlap deliberately.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/suspensionlab"


def test_table_matches_the_standard():
    from suspensionlab.physics.comfort_bands import BANDS

    assert list(BANDS) == [
        (None, 0.315, "not uncomfortable"),
        (0.315, 0.63, "a little uncomfortable"),
        (0.5, 1.0, "fairly uncomfortable"),
        (0.8, 1.6, "uncomfortable"),
        (1.25, 2.5, "very uncomfortable"),
        (2.0, None, "extremely uncomfortable"),
    ]


def test_overlap_is_reported_not_resolved_away():
    from suspensionlab.physics.comfort_bands import comfort_band

    assert comfort_band(1.9)["label"] == "very uncomfortable"
    assert comfort_band(1.9)["applicable"] == ["very uncomfortable"]
    assert comfort_band(1.3)["applicable"] == ["uncomfortable", "very uncomfortable"]
    assert comfort_band(2.1)["label"] == "extremely uncomfortable"
    assert comfort_band(None)["label"] is None


def test_open_ended_bands_are_open_and_impossible_values_get_no_band():
    """The table says "less than 0.315" and "greater than 2", so those edges are open.

    Reading them as closed put exactly 0.315 in two bands, including the mildest,
    and exactly 2.0 in both "very uncomfortable" and "extremely uncomfortable".
    A negative or non-finite acceleration is not a magnitude at all, so it gets
    no band rather than being read as the calmest one.
    """
    from suspensionlab.physics.comfort_bands import comfort_bands

    assert comfort_bands(0.3149) == ["not uncomfortable"]
    assert comfort_bands(0.315) == ["a little uncomfortable"]
    assert comfort_bands(0.63) == ["a little uncomfortable", "fairly uncomfortable"]
    assert comfort_bands(2.0) == ["very uncomfortable"]
    assert comfort_bands(2.0001) == ["very uncomfortable", "extremely uncomfortable"]
    for bad in (-0.001, -5.0, float("nan"), float("inf"), float("-inf")):
        assert comfort_bands(bad) == [], f"{bad!r} must get no band"


def test_every_surface_uses_the_shared_table():
    for rel in (
        "physics/quarter_car.py",
        "backend/services/report_service.py",
        "backend/api/routes/durability_routes.py",
    ):
        text = (SRC / rel).read_text()
        assert "comfort_bands" in text, f"{rel} does not use the shared table"


def test_former_private_tables_are_gone():
    qc = (SRC / "physics/quarter_car.py").read_text()
    assert "SLIGHTLY UNCOMFORTABLE" not in qc, "the private five-step ladder is back"
    rep = (SRC / "backend/services/report_service.py").read_text()
    assert 'else "UNCOMFORTABLE"' not in rep, "the table that stopped at UNCOMFORTABLE is back"
    dur = (SRC / "backend/api/routes/durability_routes.py").read_text()
    assert "rms_accel_wk < 0.5:" not in dur, "the non-standard cut points are back"


def test_insights_panel_uses_the_server_rating_and_drops_the_nausea_claim():
    text = (ROOT / "frontend/components/SmartInsights.tsx").read_text()
    assert "comfort_rating" in text
    assert "nausea" not in text.lower(), "the unsourced nausea threshold is back"
