"""P1-10: the digital twin must not report a train R2 as its holdout score.

Before this change, create_digital_twin_from_calibration fell back to
calibration_report.train_r2 when no validation_r2 or holdout_r2 was present,
then multiplied it by 100 as the validation score. A model fitted to the data
was therefore scored on the same data and came out looking validated.
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src/suspensionlab/physics/digital_twin.py"


def test_train_r2_is_not_used_as_the_holdout_score():
    text = SRC.read_text()
    assert "holdout_r2 = float(calibration_report.train_r2)" not in text, (
        "the train-R2 fallback is back: a fitted model would be scored on its own data"
    )
    assert "is not a holdout" in text, "the comment explaining the rule is missing"


def test_no_held_out_score_leaves_the_twin_unvalidated():
    """Behavioural: a report with only a train R2 must leave the twin's validation score
    unset. Zero would read as "validated at zero"; the field is None instead."""
    from types import SimpleNamespace

    from suspensionlab.physics.digital_twin import create_digital_twin_from_calibration

    twin = create_digital_twin_from_calibration(
        SimpleNamespace(train_r2=0.87, total_telemetry_samples=12000)
    )
    assert twin.validation_score_pct is None, (
        "a report with no held-out score must leave the twin unvalidated, not scored zero"
    )
    assert twin.calibration_result.holdout_r2 is None
    assert twin.to_dict()["validation_score_pct"] is None
