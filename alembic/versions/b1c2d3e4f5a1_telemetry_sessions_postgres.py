"""persist telemetry sessions in neon postgres with organization and user scoping

Revision ID: b1c2d3e4f5a1
Revises: a1b2c3d4e5f7
Create Date: 2026-11-29

Wave 15 telemetry persistence:
- telemetry_sessions table stores uploaded session analyses scoped by organization_id and user_id.
- Full JSON record payload replaces ephemeral /tmp filesystem fallback.
- Compatible with SQLite test suite and PostgreSQL production RLS.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b1c2d3e4f5a1"
down_revision = "a1b2c3d4e5f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.Uuid(as_uuid=True) if is_sqlite else postgresql.UUID(as_uuid=True)
    json_type = sa.JSON() if is_sqlite else postgresql.JSONB()

    if "telemetry_sessions" not in tables:
        op.create_table(
            "telemetry_sessions",
            sa.Column("id", uuid_type, primary_key=True),
            sa.Column("session_id", sa.String(length=128), nullable=True),
            sa.Column("session_number", sa.Integer(), nullable=True),
            sa.Column("session_code", sa.String(length=32), nullable=True),
            sa.Column("track_name", sa.String(length=128), nullable=True, server_default="Uploaded Session"),
            sa.Column("vehicle_id", sa.String(length=128), nullable=True, server_default="CAR-UPLOADED"),
            sa.Column("setup_id", sa.String(length=128), nullable=True, server_default="SETUP-UPLOADED"),
            sa.Column("channels", json_type, nullable=True),
            sa.Column("summary_metrics", json_type, nullable=True),
            sa.Column("sample_count", sa.Integer(), nullable=True, server_default="0"),
            sa.Column("duration_s", sa.Float(), nullable=True, server_default="0.0"),
            sa.Column("artifact_hash", sa.String(length=64), nullable=True),
            sa.Column("name", sa.String(length=255), nullable=True),
            sa.Column("filename", sa.String(length=255), nullable=True),
            sa.Column("pipeline_status", sa.String(length=64), nullable=True),
            sa.Column("record", json_type, nullable=True),
            sa.Column("organization_id", uuid_type, nullable=True),
            sa.Column("user_id", uuid_type, nullable=True),
            sa.Column("team_id", uuid_type, nullable=True),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_telemsess_session_id", "telemetry_sessions", ["session_id"], unique=False)
        op.create_index("ix_telemsess_org_ts", "telemetry_sessions", ["organization_id", "created_at"])
        op.create_index("ix_telemsess_user_ts", "telemetry_sessions", ["user_id", "created_at"])
    else:
        existing_cols = {c["name"] for c in inspector.get_columns("telemetry_sessions")}
        if "organization_id" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("organization_id", uuid_type, nullable=True))
        if "session_id" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("session_id", sa.String(length=128), nullable=True))
        if "name" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("name", sa.String(length=255), nullable=True))
        if "filename" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("filename", sa.String(length=255), nullable=True))
        if "pipeline_status" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("pipeline_status", sa.String(length=64), nullable=True))
        if "record" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("record", json_type, nullable=True))
        if "uploaded_at" not in existing_cols:
            op.add_column("telemetry_sessions", sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True))

        if not is_sqlite:
            for col_info in inspector.get_columns("telemetry_sessions"):
                col_name = col_info["name"]
                if col_name in ["session_number", "session_code", "track_name", "vehicle_id", "setup_id", "channels", "summary_metrics", "artifact_hash"]:
                    if not col_info.get("nullable", True):
                        try:
                            op.alter_column("telemetry_sessions", col_name, nullable=True, existing_type=col_info["type"])
                        except Exception:
                            try:
                                op.alter_column("telemetry_sessions", col_name, nullable=True)
                            except Exception:
                                pass

        existing_indexes = {i["name"] for i in inspector.get_indexes("telemetry_sessions")}
        if "ix_telemsess_session_id" not in existing_indexes:
            op.create_index("ix_telemsess_session_id", "telemetry_sessions", ["session_id"], unique=False)
        if "ix_telemsess_org_ts" not in existing_indexes:
            op.create_index("ix_telemsess_org_ts", "telemetry_sessions", ["organization_id", "created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    if "telemetry_sessions" in tables:
        existing_cols = {c["name"] for c in inspector.get_columns("telemetry_sessions")}
        for col in ["uploaded_at", "record", "pipeline_status", "filename", "name", "session_id", "organization_id"]:
            if col in existing_cols:
                try:
                    op.drop_column("telemetry_sessions", col)
                except Exception:
                    pass
