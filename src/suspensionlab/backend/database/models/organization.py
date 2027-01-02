"""
backend/database/models/organization.py
=======================================
Top-level multi-tenant Organization model for SuspensionLab PRO Enterprise.
Encompasses Teams, Users, Billing, Data Policies, Regional Residency, SAML 2.0, and SCIM.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    func,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship

from suspensionlab.backend.database.core import Base
from suspensionlab.shared.models import PlanTier

# The tier vocabulary, taken from the enum rather than typed out, so a tier added to PlanTier
# appears here without anyone remembering to edit a second list. The migration that puts this
# constraint on a live database freezes its own copy (alembic/c5d6e7f8a9b0_...), and
# tests/test_org_plan_default_and_vocabulary.py holds the two together.
_PLAN_VOCABULARY = tuple(tier.value for tier in PlanTier)
_PLAN_IN_LIST = ", ".join(f"'{value}'" for value in _PLAN_VOCABULARY)


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = (
        Index("ix_orgs_slug", "slug", unique=True),
        Index("ix_orgs_billing_customer", "billing_customer_id"),
        # A tier column that accepts any string accepts a typo, and a typo reads as a tier.
        CheckConstraint(f"plan IN ({_PLAN_IN_LIST})", name="ck_organizations_plan_vocabulary"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, nullable=False)

    # Billing & Subscription
    # Server default and ORM default both FREE. The database used to default this to the top
    # tier, so any insert path that forgot to name a plan handed out ENTERPRISE by omission.
    plan = Column(
        String(20),
        default=PlanTier.FREE.value,
        server_default="FREE",
        nullable=False,
    )
    billing_customer_id = Column(String(255), nullable=True)
    billing_subscription_id = Column(String(255), nullable=True)
    subscription_status = Column(String(50), default="active", nullable=False)
    # UNUSED: nothing reads max_seats. It is written on organization creation and
    # by the trial service, but no invitation or seat check enforces it, so it must
    # not be read as a seat gate. Team Pass seats are unlimited by product decision
    # (Dec 2026). Kept as a column only to avoid a drop migration on live data.
    max_seats = Column(Integer, default=50, nullable=False)
    max_teams = Column(Integer, default=10, nullable=False)

    # Data Residency & Governance
    data_region = Column(String(32), default="eu-central", nullable=False)  # eu-central, us-east, etc.
    data_retention_days = Column(Integer, default=365, nullable=False)       # Default retention for general records
    telemetry_retention_days = Column(Integer, default=90, nullable=False)   # High-frequency telemetry retention
    audit_retention_days = Column(Integer, default=2555, nullable=False)     # Audit logs (7 years for compliance)
    auto_archive_enabled = Column(Boolean, default=True, nullable=False)

    # Allowed Authentication Providers (comma-separated: "local,oidc,saml")
    allowed_auth_providers = Column(String(255), default="local,oidc,saml", nullable=False)

    # SAML 2.0 Enterprise Configuration
    saml_enabled = Column(Boolean, default=False, nullable=False)
    saml_idp_entity_id = Column(String(512), nullable=True)
    saml_idp_sso_url = Column(String(1024), nullable=True)
    saml_idp_x509_cert = Column(Text, nullable=True)
    saml_sp_entity_id = Column(String(512), nullable=True)

    # SCIM 2.0 Enterprise Provisioning Configuration
    scim_enabled = Column(Boolean, default=False, nullable=False)
    scim_token_prefix = Column(String(32), nullable=True)
    scim_token_hash = Column(String(255), nullable=True)
    scim_token_expires_at = Column(DateTime(timezone=True), nullable=True)

    # Timestamps & Soft-Delete
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    teams = relationship("Team", back_populates="organization", cascade="all, delete-orphan")
    users = relationship("User", back_populates="organization")
    invitations = relationship("OrganizationInvitation", back_populates="organization", cascade="all, delete-orphan")
    scim_groups = relationship("SCIMGroup", back_populates="organization", cascade="all, delete-orphan")

    def is_active(self) -> bool:
        return self.deleted_at is None and self.subscription_status in ("active", "trialing")
