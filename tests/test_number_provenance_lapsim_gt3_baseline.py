"""P1-21: the lap-sim GT3 defaults must not be described as a published baseline.

GT3 cars are balanced per event by BoP; no series publishes a baseline Cd, Cl,
mu or power curve. Nothing in the repository cited a publication for these.
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src/suspensionlab/physics/lap_sim.py"


def test_no_published_baseline_claim():
    text = SRC.read_text()
    for claim in (
        "published FIA GT3 baseline",
        "Realistic published FIA GT3 aero",
        "# FIA GT3 race car mass incl. driver & fuel",
    ):
        assert claim not in text, f"unsourced publication claim is back: {claim!r}"


def test_defaults_are_described_as_class_typical():
    text = SRC.read_text()
    assert "class-typical GT3 figure" in text
    assert "no series publishes a baseline Cd" in text
