"""
backend/database/models/inline_solve_lease.py
=============================================
One row per in-flight inline solver request: the durable form of the per-plan
concurrency cap.

The cap used to live in a Redis counter inside `inline_compute_guard`. Production
runs with Redis disabled in process (`redis: disabled_in_process` on /ready), so
the counter never existed, the guard logged "inline concurrency cap not enforced"
and let the request through, and every inline solver route ran uncapped on every
plan. That is what `core/inline_leases.py` and this table replace.

The shape is the one the job registry already uses (`assert_user_concurrency`
over `jobs`) and the one the lap-run registry uses (`lapsim_runs.submit`): the
row is the lease, `last_heartbeat` is the proof the process holding it is alive,
and a row whose heartbeat stopped is reaped rather than counted, so a process
killed mid-solve cannot lock an account out.

No foreign key to `users`, deliberately: a lease is transient bookkeeping, it
must not take a lock on the account row, must not block a user deletion, and a
lease that outlives its user is removed by the same heartbeat rule as any other
dead one.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, Index, String, Uuid
from sqlalchemy.sql import func

from suspensionlab.backend.database.core import Base


class InlineSolveLease(Base):
    __tablename__ = "inline_solve_leases"
    __table_args__ = (
        Index("ix_inline_solve_leases_user_heartbeat", "user_id", "last_heartbeat"),
    )

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid(as_uuid=True), nullable=False)
    plan = Column(String(32), nullable=False, default="FREE")
    route = Column(String(255), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_heartbeat = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
