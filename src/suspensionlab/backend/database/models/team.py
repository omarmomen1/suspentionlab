"""
backend/database/models/team.py
Team model for Enterprise workspace sharing.
"""
from sqlalchemy import String, DateTime, Integer, func, Column, Text, ForeignKey, Uuid
from sqlalchemy.orm import relationship
import uuid
from suspensionlab.backend.database.core import Base


class Team(Base):
    __tablename__ = "teams"

    id         = Column(Uuid, primary_key=True, default=uuid.uuid4)
    name       = Column(String(255), nullable=False)
    slug       = Column(String(255), unique=True, index=True, nullable=False)
    owner_id   = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # Same rule as organizations: a team nobody has paid for must not be born
    # on the paid tier. The two routes that create teams pass the plan
    # explicitly (teams_routes from the buyer's Team Pass, organization_routes
    # from the organization's stored tier); this default is the fail-closed floor.
    plan       = Column(String(20), default="FREE", nullable=False)
    # Mirrors users.plan_ends_at: when the owning Team Pass subscription is
    # cancelled, members keep the team's plan until the end of the paid period.
    # auth.py treats the team's plan as FREE once this timestamp passes.
    plan_ends_at = Column(DateTime(timezone=True), nullable=True)
    # Team Pass seat cap, copied from the buyer's users.team_pass_seats when the
    # team is created. NULL = unlimited (legacy teams, SLPRO direct-invoice keys).
    # invitations in teams_routes.py enforce this when set.
    seat_count = Column(Integer, nullable=True)
    # Data residency (Tier C1): which regional stack holds this team's data.
    data_region = Column(String(32), nullable=False, server_default="eu-central")
    # Organization Hierarchy (Enterprise Multi-Tenancy)
    organization_id = Column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="teams")
    members = relationship("User", back_populates="team", foreign_keys="[User.team_id]")
    jobs = relationship("JobRecord", back_populates="team")
    profiles = relationship("VehicleProfile", back_populates="team")
    sessions = relationship("SimSession", back_populates="team")
