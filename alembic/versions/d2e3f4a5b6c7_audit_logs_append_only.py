"""audit_logs append-only: reject UPDATE/DELETE/TRUNCATE, organization_id becomes a plain UUID snapshot

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-11-30

ADDITIVE for data: no row is changed, no column is dropped.
1. Drops the foreign key audit_logs.organization_id -> organizations.id (it was ON DELETE SET NULL, which
   rewrote ledger rows when an organization was deleted). The column stays, as an immutable UUID snapshot.
2. Adds a BEFORE UPDATE OR DELETE row trigger and a BEFORE TRUNCATE trigger that raise an error.
PostgreSQL only. SQLite (local dev and unit tests) has no such trigger and no migration effect here.
Rows already NULLed by an earlier organization delete cannot be restored.
Reversible: downgrade drops both triggers and the function and restores the SET NULL foreign key (NOT VALID,
so existing rows are not rechecked).
"""
from alembic import op
import sqlalchemy as sa

revision = "d2e3f4a5b6c7"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if not _is_postgres():
        return
    bind = op.get_bind()
    for fk in sa.inspect(bind).get_foreign_keys("audit_logs"):
        if fk.get("referred_table") == "organizations" and fk.get("name"):
            op.drop_constraint(fk["name"], "audit_logs", type_="foreignkey")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION audit_logs_reject_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only: % is not allowed', TG_OP
                USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER audit_logs_no_update_delete BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_reject_mutation()"
    )
    op.execute(
        "CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_reject_mutation()"
    )


def downgrade() -> None:
    if not _is_postgres():
        return
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_update_delete ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_reject_mutation()")
    op.execute(
        "ALTER TABLE audit_logs ADD CONSTRAINT fk_audit_logs_organization "
        "FOREIGN KEY (organization_id) REFERENCES organizations (id) ON DELETE SET NULL NOT VALID"
    )
