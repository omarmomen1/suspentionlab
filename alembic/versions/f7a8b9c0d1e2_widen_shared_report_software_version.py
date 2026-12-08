"""widen shared_reports.software_version to fit a commit sha

The column was varchar(32), and report_service.create_from_run writes
``resolve_build_id()`` into it. That returns GIT_COMMIT / VERCEL_GIT_COMMIT_SHA /
SOURCE_COMMIT / COMMIT_SHA / GITHUB_SHA when any of them is set, which is a
40-character git commit in CI and in the deployed image (Dockerfile sets
``ENV GIT_COMMIT`` from the build arg, Render passes RENDER_GIT_COMMIT in).

Postgres rejects the insert outright - ``value too long for type character
varying(32)`` - so POST /api/v1/reports/create_from_run answered 500 in
production. SQLite ignores column lengths, so the whole suite was blind to it
until tests/test_phase6_6_phase7_4_integration_hostile.py's report test ran with a
real Postgres underneath.

Widening a varchar in Postgres is a catalog change, not a table rewrite, so this
is fast and safe to run against a serving database; it takes an ACCESS EXCLUSIVE
lock on shared_reports for the duration of the ALTER, which is milliseconds.

Revision ID: f7a8b9c0d1e2
Revises: e4a7c1d9b2f6
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, Sequence[str], None] = "e4a7c1d9b2f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("shared_reports", schema=None) as batch_op:
        batch_op.alter_column(
            "software_version",
            existing_type=sa.String(length=32),
            type_=sa.String(length=64),
            existing_nullable=True,
        )


def downgrade() -> None:
    # Narrowing back would fail, or silently cut, any row that already holds a
    # commit sha. Clear those first if this ever has to run.
    with op.batch_alter_table("shared_reports", schema=None) as batch_op:
        batch_op.alter_column(
            "software_version",
            existing_type=sa.String(length=64),
            type_=sa.String(length=32),
            existing_nullable=True,
        )
