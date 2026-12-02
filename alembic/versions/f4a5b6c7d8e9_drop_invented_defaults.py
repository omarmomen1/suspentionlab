"""Drop invented vehicle, setup and author values from user-created records.

Columns become nullable so a record created without them stores NULL.
Existing rows are left as they are.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f4a5b6c7d8e9"
down_revision: Union[str, None] = "e3f4a5b6c7d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ("engineering_questions", "vehicle_id", sa.String(128)),
    ("engineering_questions", "setup_id", sa.String(128)),
    ("engineering_experiments", "author", sa.String(100)),
    ("engineering_experiments", "vehicle_version", sa.String(50)),
    ("engineering_experiments", "setup_version", sa.String(50)),
    ("engineering_experiments", "model_version", sa.String(50)),
    ("engineering_decisions", "author", sa.String(120)),
    ("timeline_events", "author", sa.String(120)),
    ("timeline_events", "vehicle_ref", sa.String(120)),
    ("timeline_events", "setup_ref", sa.String(120)),
    ("timeline_events", "model_version", sa.String(64)),
]


def upgrade() -> None:
    for table, col, typ in _COLUMNS:
        with op.batch_alter_table(table) as b:
            b.alter_column(col, existing_type=typ, nullable=True)


def downgrade() -> None:
    # Restoring NOT NULL needs a value for NULL rows; use an empty string rather than an invented name.
    for table, col, typ in _COLUMNS:
        op.execute(sa.text(f"UPDATE {table} SET {col} = '' WHERE {col} IS NULL"))
        with op.batch_alter_table(table) as b:
            b.alter_column(col, existing_type=typ, nullable=False)
