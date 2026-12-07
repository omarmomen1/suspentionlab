"""
backend/database/models/trial_run.py
====================================
One run of a metered action, and the trial unit it carries.

A trial execution used to be counted by the endpoint call. One click in the studio
fans out into several calls, so the customer was charged several times for a single
action. A run is the unit instead: the first call of an action opens the run and
carries the charge, and the calls that belong to the same action join it by id.

Rows are written once and then only updated in two ways: ``calls`` counts the
computations served by the run, and ``charged_at`` is set exactly once, by the
first computation that succeeds.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Index, Integer, String, Uuid

from suspensionlab.backend.database.core import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TrialRun(Base):
    __tablename__ = "trial_runs"
    __table_args__ = (Index("ix_trial_runs_user_created", "user_id", "created_at"),)

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(String(64), nullable=False, index=True)
    action = Column(String(32), nullable=False, default="simulate")
    calls = Column(Integer, nullable=False, default=0)
    # Set once, by the first computation this run is charged for. NULL means the
    # run has not yet produced anything the customer could be billed for.
    charged_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    def to_dict(self) -> dict:
        return {
            "run_id": str(self.id),
            "action": self.action,
            "calls": int(self.calls or 0),
            "charged": self.charged_at is not None,
        }
