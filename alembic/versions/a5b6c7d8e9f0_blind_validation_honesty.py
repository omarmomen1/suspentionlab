"""Blind validations: fit_r2 may be NULL, and rows from the old fabricated path are invalidated.

The old validation compared measured lat_g with measured * 1.02 plus a small sine, and wrote a
fixed fit_r2 of 0.942 and decision_id DEC-12. Those rows carry a number that says the model was
right without any model being run. They are marked INVALIDATED and their R2 values are cleared.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a5b6c7d8e9f0"
down_revision: Union[str, None] = "f4a5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("blind_validations") as b:
        b.alter_column("fit_r2", existing_type=sa.Float(), nullable=True)
        b.alter_column("holdout_r2", existing_type=sa.Float(), nullable=True)
        b.alter_column("holdout_rmse", existing_type=sa.Float(), nullable=True)
    op.execute(sa.text(
        "UPDATE blind_validations SET gate_verdict = 'INVALIDATED', fit_r2 = NULL, "
        "holdout_r2 = NULL, holdout_rmse = NULL "
        "WHERE fit_r2 = 0.942 AND decision_id = 'DEC-12'"
    ))


def downgrade() -> None:
    pass
