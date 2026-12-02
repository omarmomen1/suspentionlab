"""Fix experiment and run inserts that fail on PostgreSQL.

1. engineering_experiments.vehicle_version / setup_version / model_version were
   made nullable by editing f4a5b6c7d8e9 after it had already been applied, so a
   database that ran the first version still has NOT NULL there. An experiment
   with no vehicle or setup stores NULL and was rejected. Applied again here.
2. PHYSICS_VERSION is 52 characters. engineering_experiments.model_version was
   VARCHAR(50), and simulation_runs / shared_reports.physics_version were
   VARCHAR(32). SQLite ignores the length, PostgreSQL raises "value too long".
   All three columns become VARCHAR(64).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b6c7d8e9f0a1"
down_revision: Union[str, None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("engineering_experiments") as b:
        b.alter_column("vehicle_version", existing_type=sa.String(50), nullable=True)
        b.alter_column("setup_version", existing_type=sa.String(50), nullable=True)
        b.alter_column("model_version", existing_type=sa.String(50), type_=sa.String(64), nullable=True)
    with op.batch_alter_table("simulation_runs") as b:
        b.alter_column("physics_version", existing_type=sa.String(32), type_=sa.String(64), existing_nullable=False)
    with op.batch_alter_table("shared_reports") as b:
        b.alter_column("physics_version", existing_type=sa.String(32), type_=sa.String(64), existing_nullable=True)


def downgrade() -> None:
    # Narrowing would truncate or reject real values. Left as is on purpose.
    pass
