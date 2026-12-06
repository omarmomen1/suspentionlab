"""P3-2: the handling comparison must not return a constant confidence score.

It used to return score_pct 94.0, rating HIGH and a rationale claiming
validated tire equations and kinematics, on every comparison whatever the data.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_SRC = ROOT / "src/suspensionlab/physics/handling_analysis.py"
TSX = ROOT / "frontend/app/handling/page.tsx"


def test_confidence_is_not_a_constant():
    text = PY_SRC.read_text()
    assert '"score_pct": 94.0' not in text, "the constant 94% confidence is back"
    assert '"rating": "HIGH"' not in text, "the constant HIGH rating is back"
    assert '"rating": "NOT SCORED"' in text
    assert '"score_pct": None' in text


def test_ui_shows_not_scored_when_absent():
    text = TSX.read_text()
    assert 'score_pct == null ? "not scored"' in text, (
        "the handling page must not print a percentage when none was scored"
    )
