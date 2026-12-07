"""Inline solve leases: the durable form of the per-plan concurrency cap.

`inline_compute_guard` enforced PLAN_CONCURRENCY with a Redis counter and failed
open when Redis was unavailable. The deployed API runs with Redis disabled in
process, so that counter never existed and every inline solver route ran
uncapped on every plan.

One row per in-flight inline solve, heartbeated while the solve runs and deleted
when it ends. A row whose heartbeat stopped is reaped rather than counted, so a
process killed mid-solve cannot hold an account's slot.

Additive only. No existing table is touched.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e4a7c1d9b2f6"
down_revision: Union[str, None] = "c9d1e2f3a4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "inline_solve_leases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("plan", sa.String(length=32), nullable=False, server_default="FREE"),
        sa.Column("route", sa.String(length=255), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "last_heartbeat",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_inline_solve_leases_user_heartbeat",
        "inline_solve_leases",
        ["user_id", "last_heartbeat"],
    )


def downgrade() -> None:
    op.drop_index("ix_inline_solve_leases_user_heartbeat", table_name="inline_solve_leases")
    op.drop_table("inline_solve_leases")
