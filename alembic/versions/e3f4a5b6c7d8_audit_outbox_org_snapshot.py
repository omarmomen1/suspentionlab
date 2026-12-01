"""audit_outbox.organization_id becomes a plain UUID snapshot (matches the ORM)

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-11-30

Wave 53 removed the organizations.id foreign key from AuditLog and AuditOutbox in the ORM, but
d2e3f4a5b6c7 only dropped it on audit_logs. The database kept audit_outbox.organization_id ->
organizations.id ON DELETE SET NULL (created in z86a0b1c2d3e), so the schema and the model
disagreed and an organization delete would still rewrite outbox rows. This drops that foreign
key. The column and its data stay. PostgreSQL only; SQLite is a no-op. Reversible.
"""
from alembic import op
import sqlalchemy as sa

revision = "e3f4a5b6c7d8"
down_revision = "d2e3f4a5b6c7"
branch_labels = None
depends_on = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if not _is_postgres():
        return
    inspector = sa.inspect(op.get_bind())
    if "audit_outbox" not in inspector.get_table_names():
        return
    for fk in inspector.get_foreign_keys("audit_outbox"):
        if fk.get("referred_table") == "organizations" and fk.get("name"):
            op.drop_constraint(fk["name"], "audit_outbox", type_="foreignkey")


def downgrade() -> None:
    if not _is_postgres():
        return
    op.execute(
        "ALTER TABLE audit_outbox ADD CONSTRAINT fk_audit_outbox_organization "
        "FOREIGN KEY (organization_id) REFERENCES organizations (id) ON DELETE SET NULL NOT VALID"
    )
