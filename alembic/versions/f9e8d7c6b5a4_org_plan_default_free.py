"""organizations.plan defaults to FREE, not ENTERPRISE

Revision ID: f9e8d7c6b5a4
Revises: f7a8b9c0d1e2
Create Date: 2026-12-11

j0e1f2a3b4c5 created organizations.plan with server_default='ENTERPRISE', so a
raw INSERT that omitted the column produced a paying-tier organization with no
payment behind it. That is the same defect the create route had in Python, one
layer down: a privilege field must default to the least privilege so that
forgetting it fails closed.

This changes the column default only. No row is read or rewritten, so no
existing organization's tier changes.

Downgrade restores the old default; it does not rewrite rows either.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "f9e8d7c6b5a4"
down_revision: Union[str, Sequence[str], None] = "f7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("organizations", "plan", server_default="FREE")


def downgrade() -> None:
    op.alter_column("organizations", "plan", server_default="ENTERPRISE")
