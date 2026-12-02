"""Blind validations: fit_r2 may be NULL, and rows from the old fabricated path are invalidated.

The old validation compared measured lat_g with measured * 1.02 plus a small sine, and wrote a
fixed fit_r2 of 0.942 and decision_id DEC-12. Those rows carry a number that says the model was
right without any model being run. They are marked INVALIDATED and their R2 values are cleared.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a5b6c7d8e9f0"
down_revision: Union[str, None] = "f4a5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("blind_validations") as b:
        b.alter_column("fit_r2", existing_type=sa.Float(), nullable=True)
        b.alter_column("holdout_r2", existing_type=sa.Float(), nullable=True)
        b.alter_column("holdout_rmse", existing_type=sa.Float(), nullable=True)
    # The model no longer fills in a regime when none is given.
    with op.batch_alter_table("telemetry_investigations") as b:
        b.alter_column("affected_regime", existing_type=sa.String(128), nullable=True)
    op.execute(sa.text(
        "UPDATE blind_validations SET gate_verdict = 'INVALIDATED', fit_r2 = NULL, "
        "holdout_r2 = NULL, holdout_rmse = NULL "
        "WHERE fit_r2 = 0.942 AND decision_id = 'DEC-12'"
    ))
    _clear_downstream()


def _j(v):
    import json
    if v is None:
        return None
    return v if isinstance(v, (dict, list)) else json.loads(v)


def _dump(v):
    import json
    return json.dumps(v)


_NOTE = "Evidence removed: it came from a validation that compared a measurement with a scaled copy of itself."


def _clear_downstream() -> None:
    """Decisions and timeline events written by the old decision loop quoted its R2 and scripted
    evidence. Clear those values and say so, so no fabricated figure stays readable."""
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, validation_evidence, status FROM engineering_decisions"
    )).fetchall()
    for rid, val, status in rows:
        v = _j(val)
        if isinstance(v, dict) and v.get("holdout_r2") == 0.938 and v.get("validation_record") == "VAL-31":
            bind.execute(sa.text(
                "UPDATE engineering_decisions SET validation_evidence = :v, simulation_evidence = :e, "
                "telemetry_evidence = :e, evidence_summary = :n, status = :s WHERE id = :i"
            ), {"v": _dump({"status": "INVALIDATED", "note": _NOTE}), "e": _dump({"status": "INVALIDATED", "note": _NOTE}),
                "n": _NOTE, "s": "UNVALIDATED" if status == "VALIDATED" else status, "i": rid})
    # Approval notes from the old loop quoted the scripted R2 and an invented sign-off sentence.
    bind.execute(sa.text(
        "UPDATE engineering_approvals SET notes = :n WHERE notes LIKE '%0.938%' OR notes LIKE '%Approved for track deployment in Session%'"
    ), {"n": _NOTE})
    rows = bind.execute(sa.text("SELECT id, validation_effects FROM timeline_events")).fetchall()
    for rid, eff in rows:
        v = _j(eff)
        if isinstance(v, dict) and v.get("holdout_r2") == 0.938:
            bind.execute(sa.text(
                "UPDATE timeline_events SET validation_effects = :v, engineering_effects = :l, "
                "parameter_changes = :l, before_state = :d, after_state = :d WHERE id = :i"
            ), {"v": _dump({"status": "INVALIDATED", "note": _NOTE}), "l": _dump([]), "d": _dump({}), "i": rid})


def downgrade() -> None:
    pass
