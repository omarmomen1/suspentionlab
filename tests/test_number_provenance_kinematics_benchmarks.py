"""P2-4: kinematics benchmarks must not cite book chapters for the app's own targets,
and must not PASS on stand-in values when no sweep was supplied.

Before: with no sweep, BENCH-03 fell back to -1.20 deg static camber and BENCH-04 to
-0.040 deg/mm camber gain, then reported PASS against their own nearby targets.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/suspensionlab/physics/kinematics.py"


def test_no_sweep_is_not_run():
    kin = pytest.importorskip("suspensionlab.physics.kinematics")
    bench = {b["id"]: b for b in kin.get_kinematics_benchmarks({})}
    for bid in ("BENCH-03-STATIC-CAMBER", "BENCH-04-BUMP-CAMBER-GAIN"):
        b = bench[bid]
        assert b["status"] == "NOT_RUN", f"{bid} reported {b['status']} with no sweep supplied"
        assert b["production_value"] is None
        assert b["error_pct"] is None


def test_reference_sources_do_not_claim_the_books_state_the_values():
    text = SRC.read_text()
    for claim in (
        '"reference_source": "Milliken & Milliken RCVD (1995), Sec 16.2"',
        '"reference_source": "Carroll Smith Tune to Win (1978), Ch. 4"',
        '"reference_source": "Dixon Suspension Analysis (2009), Ch. 7"',
    ):
        assert claim not in text, f"a bare book citation is back: {claim!r}"
    assert "not a value quoted from a page" in text
