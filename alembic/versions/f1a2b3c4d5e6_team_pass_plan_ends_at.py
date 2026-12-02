"""Team Pass: plan_ends_at on users/teams, seat counts on users/teams

Revision ID: f1a2b3c4d5e6
Revises: e3f4a5b6c7d8
Create Date: 2026-12-02

Team Pass (the $499 Gumroad team product) sells an ongoing subscription. When the
buyer cancels, Gumroad's cancellation notification carries cancelled_at set to the
end of the paid period, so access must run until then instead of ending immediately
or never ending. These two columns record that end date on the buyer and on any
team they own; auth.py treats a paid plan as FREE once the timestamp passes.
NULL means no expiry (active subscription or one-time entitlement).

users.plan_ends_at / teams.plan_ends_at: when the buyer cancels, Gumroad's
cancellation notification carries cancelled_at set to the end of the paid period,
so access runs until then instead of ending immediately or never ending. auth.py
treats a paid plan as FREE once the timestamp passes. NULL means no expiry
(active subscription or one-time entitlement).

users.team_pass_seats / teams.seat_count: Team Pass sells $499 per seat per year
with the buyer choosing the seat count (Gumroad multiseat license quantity). The
purchase-time quantity is stored on the user at activation and copied onto the
team at creation; invitations enforce it. NULL means no seat cap (legacy rows,
SLPRO direct-invoice keys).

All columns are nullable with no server default, so existing rows are untouched
and no current paying customer's access changes. PostgreSQL only; SQLite is a
no-op (tests build schema from metadata). Reversible.
"""
from alembic import op
import sqlalchemy as sa

revision = "f1a2b3c4d5e6"
down_revision = "e3f4a5b6c7d8"
branch_labels = None
depends_on = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if not _is_postgres():
        return
    op.add_column("users", sa.Column("plan_ends_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("teams", sa.Column("plan_ends_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("team_pass_seats", sa.Integer(), nullable=True))
    op.add_column("teams", sa.Column("seat_count", sa.Integer(), nullable=True))


def downgrade() -> None:
    if not _is_postgres():
        return
    op.drop_column("teams", "seat_count")
    op.drop_column("users", "team_pass_seats")
    op.drop_column("teams", "plan_ends_at")
    op.drop_column("users", "plan_ends_at")
