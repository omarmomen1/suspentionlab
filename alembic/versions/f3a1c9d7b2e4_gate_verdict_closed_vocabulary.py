"""close the blind_validations.gate_verdict vocabulary

`gate_verdict` was ``character varying NOT NULL`` with **no database-level default and no check
constraint**. The only default was SQLAlchemy's ``default="PASSED"``, applied on ORM insert, so a
record that was never evaluated and was inserted without naming a verdict claimed to have passed.
A raw SQL insert would have failed loudly on NOT NULL instead, which is why the exposure is
narrower than the model suggests and why this was latent rather than live.

Measured against the deployed database before writing this (2026-12-12T09:53:14Z, api's own
DATABASE_URL, database neondb, 83 tables in public, users 64 rows):

    blind_validations            0 rows
      no_gate_evidence           0
      has_gate_evidence          0

Nothing to backfill. The whole validation and decision family is untouched in production -
engineering_decisions 0, engineering_validation_plans 0, validation_evidence_items 0,
validation_evidence_closures 0 - so this migration is unhurried, and the counts are recorded here
so the next person does not have to re-derive that it was safe.

This migration does two things, and the second is the one that closes the defect:

1. Sets the column default to 'NOT_EVALUATED', so a row that never named a verdict says so.
2. Adds a CHECK constraint restricting the column to the vocabulary below. Without it the column
   accepts any string, and a typo in a verdict reads as a verdict.

THE VOCABULARY, read off the call sites rather than invented:

    PASSED          the holdout gate threshold was met. Written by five services:
                    engineering_decision_loop_service.py:926 (holdout_r2 >= 0.85),
                    phase3l_setup_engineering_service.py:1544, phase3k1_case_service.py:1187,
                    phase3m_case_service.py:881.
    FAILED          the threshold was evaluated and not met. Written by those same four services as
                    the counterpart of PASSED.
    UNRESOLVED      the gate could not decide. phase3n_case_service.py:1243 writes
                    "PASSED" if is_passed else "UNRESOLVED" - that service never writes FAILED, so a
                    column without this value would force it to claim a failure never established.
    NOT_EVALUATED   nothing evaluated the record. The column default above, and the state a row that
                    never named a verdict must be able to report.
    PASS_CONFIRMED  a blind prediction was confirmed when the outcome was revealed (Phase 5).

PASS_CONFIRMED has no producer in src/ today. All seven of its occurrences are in the Phase 5
blind-session tests, where it is the revealed-outcome label and, in each of those files, the
distinctive string that must not leak into the agent's context, error messages or audit log. The
constraint therefore protects a value the code does not currently write. It stays because the
alternative - editing seven fixtures to fit the constraint - would erase a real domain concept to
tidy a column, and because a test writing a column value production never writes is the backend
twin of a frontend test inventing a payload the server does not produce
(todo-01M9ECR5SY5QK6JBQ6AT2R4ZKH). If the reveal step is implemented it becomes a production value;
if it never is, it is removed deliberately, with this note in this place.

Revision ID: f3a1c9d7b2e4
Revises: f7a8b9c0d1e2
"""
from alembic import op

revision = "f3a1c9d7b2e4"
down_revision = "f7a8b9c0d1e2"
branch_labels = None
depends_on = None

TABLE = "blind_validations"
CONSTRAINT = "ck_blind_validations_gate_verdict"
VERDICTS = ("NOT_EVALUATED", "PASSED", "FAILED", "UNRESOLVED", "PASS_CONFIRMED")


def upgrade() -> None:
    # Batch mode so the same migration works on SQLite, where ALTER TABLE cannot add a constraint
    # and the suite's migration tests run. On Postgres it emits plain ALTER TABLE.
    with op.batch_alter_table(TABLE) as batch:
        batch.alter_column("gate_verdict", server_default="NOT_EVALUATED", existing_nullable=False)
        batch.create_check_constraint(
            CONSTRAINT,
            "gate_verdict IN ('NOT_EVALUATED', 'PASSED', 'FAILED', 'UNRESOLVED', 'PASS_CONFIRMED')",
        )


def downgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint(CONSTRAINT, type_="check")
        batch.alter_column("gate_verdict", server_default=None, existing_nullable=False)
