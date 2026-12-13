"""organizations.plan: the database default stops handing out the top tier

Read from the live database on 2026-12-13 (Neon, neondb), not from the model:

    organizations.plan | character varying(20) | NOT NULL | DEFAULT 'ENTERPRISE'::character varying

The only constraint on the table was the primary key. There was no check constraint and no enum
type behind the column, so it accepted any string, and the server default was the highest tier.
#622 made the column unreachable from a client request - plan is stripped from the create models
and derived server-side - so the default only fires on an insert path that does not name a plan.
That is latent rather than live, and it is still a pricing decision made by omission: the next
insert path that forgets hands out ENTERPRISE, and Team Pass sells at $499 a seat.

The counts taken with that read, so the next person does not have to re-derive that this was safe:

    SELECT plan, count(*) FROM organizations GROUP BY plan  ->  TRIAL 34, PRO 1   (35 rows)

No row held 'ENTERPRISE', so nothing was sitting on the default at the time of the read. The
caveat that belongs with that zero: the table cannot tell a row that was defaulted and later
changed from a row that named its plan, and audit_logs held no ORGANIZATION_CREATED events at all
(135 rows, none of that event), so no organization's creation plan can be reconstructed.

Both changes are in one batch so the migration works on SQLite as well as Postgres, which is the
dialect the suite builds its schema from.

Revision ID: c5d6e7f8a9b0
Revises: b3c4d5e6f7a8
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, Sequence[str], None] = "b3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Frozen here on purpose. A migration must not import the application enum: the enum will change
# and this revision has to keep meaning what it meant the day it ran. The model builds its own
# copy from PlanTier, and tests/test_org_plan_default_and_vocabulary.py asserts the two sets are
# equal, so a tier added to the code without a migration fails the suite instead of drifting.
PLAN_VOCABULARY = ("FREE", "PRO", "TEAM", "ENTERPRISE", "PAST_DUE", "TRIAL")
SERVER_DEFAULT = "FREE"
CONSTRAINT_NAME = "ck_organizations_plan_vocabulary"


def upgrade() -> None:
    plan_in = ", ".join(f"'{value}'" for value in PLAN_VOCABULARY)
    with op.batch_alter_table("organizations", schema=None) as batch_op:
        batch_op.alter_column(
            "plan",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            existing_server_default="ENTERPRISE",
            server_default=SERVER_DEFAULT,
        )
        batch_op.create_check_constraint(CONSTRAINT_NAME, f"plan IN ({plan_in})")


def downgrade() -> None:
    with op.batch_alter_table("organizations", schema=None) as batch_op:
        batch_op.drop_constraint(CONSTRAINT_NAME, type_="check")
        batch_op.alter_column(
            "plan",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            existing_server_default=SERVER_DEFAULT,
            server_default="ENTERPRISE",
        )
