"""apexsim run registry: insert-only sealed run records and conservation budgets

Revision ID: c1d2e3f4a5b6
Revises: b1c2d3e4f5a1
Create Date: 2026-11-29

ADDITIVE ONLY: creates two new tables, touches no existing table. Reversible: downgrade drops them
(and with them any stored run records).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c1d2e3f4a5b6"
down_revision = "b1c2d3e4f5a1"
branch_labels = None
depends_on = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "apexsim_run_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_key", sa.String(64), nullable=False),
        sa.Column("run_id", sa.String(80), nullable=False),
        sa.Column("owner_user_id", sa.String(64), nullable=False),
        sa.Column("label", sa.String(16), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("export_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("record", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("scope_key", "run_id", name="uq_apexsim_run_scope_run"),
    )
    op.create_index("ix_apexsim_run_records_scope_key", "apexsim_run_records", ["scope_key"])
    op.create_table(
        "apexsim_budget_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_key", sa.String(64), nullable=False),
        sa.Column("run_id", sa.String(80), nullable=False),
        sa.Column("reference_run_id", sa.String(80), nullable=False),
        sa.Column("owner_user_id", sa.String(64), nullable=False),
        sa.Column("delta_s", sa.Float(), nullable=False),
        sa.Column("conservation_check_s", sa.Float(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("budget", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("scope_key", "run_id", "reference_run_id", name="uq_apexsim_budget_scope_runs"),
    )
    op.create_index("ix_apexsim_budget_scope_run", "apexsim_budget_records", ["scope_key", "run_id"])


def downgrade() -> None:
    op.drop_index("ix_apexsim_budget_scope_run", table_name="apexsim_budget_records")
    op.drop_table("apexsim_budget_records")
    op.drop_index("ix_apexsim_run_records_scope_key", table_name="apexsim_run_records")
    op.drop_table("apexsim_run_records")
