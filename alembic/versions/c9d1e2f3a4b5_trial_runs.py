"""Trial runs: the unit of a metered action.

A trial execution used to be counted per endpoint call, so one studio action that
fans out into four calls drew the trial counter down by four. ``trial_runs`` gives
those calls one row to share: the row carries the single charge, the call count,
and the moment it was charged.

Additive only. No existing table is touched.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d1e2f3a4b5"
down_revision: Union[str, None] = "b6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create ``trial_runs``, tolerating a database that already has it.

    The API process runs ``Base.metadata.create_all`` on start-up
    (``src/suspensionlab/backend/api/main.py``), so a deployment of the code
    that declares this table can reach production before the migration that
    would have created it. When that happens this migration used to abort with
    ``relation "trial_runs" already exists``, which stopped every later
    deployment at the migration step.

    The migration is therefore a no-op for the table when it is already there,
    and it adds only the indexes that are missing. It stays additive: nothing
    existing is altered or dropped.
    """
    inspector = sa.inspect(op.get_bind())
    if "trial_runs" not in inspector.get_table_names():
        op.create_table(
            "trial_runs",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.String(length=64), nullable=False),
            sa.Column("action", sa.String(length=32), nullable=False, server_default="simulate"),
            sa.Column("calls", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("charged_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        inspector = sa.inspect(op.get_bind())

    existing_indexes = {index["name"] for index in inspector.get_indexes("trial_runs")}
    if "ix_trial_runs_user_id" not in existing_indexes:
        op.create_index("ix_trial_runs_user_id", "trial_runs", ["user_id"])
    if "ix_trial_runs_user_created" not in existing_indexes:
        op.create_index("ix_trial_runs_user_created", "trial_runs", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_trial_runs_user_created", table_name="trial_runs")
    op.drop_index("ix_trial_runs_user_id", table_name="trial_runs")
    op.drop_table("trial_runs")
