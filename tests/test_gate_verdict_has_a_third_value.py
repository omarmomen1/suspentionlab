"""A record nothing evaluated must not read as a pass.

`gate_verdict` defaulted to "PASSED" on the model, so an ORM insert that never named a verdict
claimed one. The column had no database default and no check constraint, so the model default was
the only thing saying "PASSED" - and a typo in the column was accepted and read as a verdict.

Measured before the change: blind_validations had 0 rows, so nothing needed backfilling.
"""
from __future__ import annotations

from sqlalchemy import CheckConstraint

from suspensionlab.backend.database.models.decision_loop import BlindValidationRecord

COLUMN = BlindValidationRecord.__table__.c.gate_verdict


def test_the_default_is_not_evaluated():
    assert COLUMN.default.arg == "NOT_EVALUATED"


def test_the_column_accepts_only_the_three_verdicts():
    checks = [c for c in BlindValidationRecord.__table__.constraints if isinstance(c, CheckConstraint)]
    named = {c.name: str(c.sqltext) for c in checks}
    assert "ck_blind_validations_gate_verdict" in named
    text = named["ck_blind_validations_gate_verdict"]
    for verdict in ("NOT_EVALUATED", "PASSED", "FAILED"):
        assert verdict in text


def test_the_column_is_still_not_nullable():
    """NOT_EVALUATED is a value, not an absence: nulls would reintroduce the ambiguity."""
    assert COLUMN.nullable is False
