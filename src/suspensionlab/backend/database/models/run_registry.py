"""Insert-only registry of sealed ApexSim run records and conservation budgets (wave 18).

Additive tables only. Rows are never updated or deleted by the application. `scope_key`
is the organization id when the caller has one, otherwise the user id, so tenants cannot
see each other's runs.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Index, String, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

from suspensionlab.backend.database.core import Base

JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ApexRunRecord(Base):
    __tablename__ = "apexsim_run_records"
    __table_args__ = (UniqueConstraint("scope_key", "run_id", name="uq_apexsim_run_scope_run"),)

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    scope_key = Column(String(64), nullable=False, index=True)
    run_id = Column(String(80), nullable=False)
    owner_user_id = Column(String(64), nullable=False)
    label = Column(String(16), nullable=False)
    sha256 = Column(String(64), nullable=False)
    export_allowed = Column(Boolean, nullable=False, default=False)
    record = Column(JSON_TYPE, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ApexBudgetRecord(Base):
    __tablename__ = "apexsim_budget_records"
    __table_args__ = (
        UniqueConstraint("scope_key", "run_id", "reference_run_id", name="uq_apexsim_budget_scope_runs"),
        Index("ix_apexsim_budget_scope_run", "scope_key", "run_id"),
    )

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    scope_key = Column(String(64), nullable=False)
    run_id = Column(String(80), nullable=False)
    reference_run_id = Column(String(80), nullable=False)
    owner_user_id = Column(String(64), nullable=False)
    delta_s = Column(Float, nullable=False)
    conservation_check_s = Column(Float, nullable=False)
    sha256 = Column(String(64), nullable=False)
    budget = Column(JSON_TYPE, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
