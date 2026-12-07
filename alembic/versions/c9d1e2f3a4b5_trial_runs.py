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
    op.create_table(
        "trial_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False, server_default="simulate"),
        sa.Column("calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("charged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_trial_runs_user_id", "trial_runs", ["user_id"])
    op.create_index("ix_trial_runs_user_created", "trial_runs", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_trial_runs_user_created", table_name="trial_runs")
    op.drop_index("ix_trial_runs_user_id", table_name="trial_runs")
    op.drop_table("trial_runs")
