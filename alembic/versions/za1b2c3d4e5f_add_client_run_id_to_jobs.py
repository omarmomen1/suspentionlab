"""add client_run_id to jobs

The id the client generated for a run, so a retry that lost its answer is given the job it
already started instead of a second job and a second charge.

Revision ID: za1b2c3d4e5f
Revises: f7a8b9c0d1e2
"""
from alembic import op
import sqlalchemy as sa

revision = "za1b2c3d4e5f"
down_revision = "f7a8b9c0d1e2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", sa.Column("client_run_id", sa.String(length=128), nullable=True))
    op.create_index("ix_jobs_client_run_id", "jobs", ["client_run_id"], unique=False)


def downgrade():
    op.drop_index("ix_jobs_client_run_id", table_name="jobs")
    op.drop_column("jobs", "client_run_id")
