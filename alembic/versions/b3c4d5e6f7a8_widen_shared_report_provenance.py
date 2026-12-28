"""widen shared_reports.provenance so a server-executed state fits

The column was varchar(20). #683 stopped labelling a server-executed run with a thin reference set
as "client-asserted" and started writing "server_executed_missing_references" - 34 characters. On
Postgres that INSERT is rejected outright, ``value too long for type character varying(20)``, so
POST /api/v1/reports/create_from_run answered 500 in production, no SharedReport row was written,
and the report page's share button had nothing to point at: a fresh trial could not create a share
link at all. SQLite ignores column lengths, so the whole suite was blind to it - the same blindness
that let f7a8b9c0d1e2 through on software_version in this same table.

Widening a varchar in Postgres is a catalog change, not a table rewrite, so this is fast and safe
against a serving database; it holds an ACCESS EXCLUSIVE lock on shared_reports for milliseconds.

Revision ID: b3c4d5e6f7a8
Revises: f7a8b9c0d1e2
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "f7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("shared_reports", schema=None) as batch_op:
        batch_op.alter_column(
            "provenance",
            existing_type=sa.String(length=20),
            type_=sa.String(length=64),
            existing_nullable=False,
            existing_server_default="client-asserted",
        )


def downgrade() -> None:
    # Narrowing back would fail on any row holding a longer state. Rewrite those to
    # "client-asserted" first if this ever has to run.
    with op.batch_alter_table("shared_reports", schema=None) as batch_op:
        batch_op.alter_column(
            "provenance",
            existing_type=sa.String(length=64),
            type_=sa.String(length=20),
            existing_nullable=False,
            existing_server_default="client-asserted",
        )
