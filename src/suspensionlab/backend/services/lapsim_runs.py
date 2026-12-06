"""
backend/services/lapsim_runs.py
================================
Submit-then-poll execution for the 14-DOF lap run.

Why this exists
---------------
``POST /api/v1/lapsim/run`` used to hold one HTTP request open for the whole
solve. A 14-DOF lap on the free API instance takes about two minutes (measured
117.5 s and 126.0 s on 2026-12-06), and the studio's own rewrite proxy gives up
at 30 s (Next's ``experimental.proxyTimeout`` default; the proxy answers HTTP
500 with the 21-byte body "Internal Server Error"). The solver finished and the
answer was discarded in transport.

The run is now a row in the ``jobs`` table plus a task in the API process, and
the page polls. State lives in Postgres rather than in this process because the
container runs ``uvicorn --workers 2``: the poll can land on the worker that did
not start the run.

What this module does NOT do
----------------------------
- It does not change the solver, the track, or any number the solver produces.
  It calls the same code path the synchronous route calls.
- It does not claim a run succeeded. A run is COMPLETED only when the solver
  returned a payload; anything else is FAILED with the exception's own words.
- It does not hide a dead run. A run whose heartbeat stopped (instance restart,
  process death) is reported as failed with that reason, not as "running".
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.job import JobRecord

logger = logging.getLogger(__name__)

LAP_RUN_JOB_TYPE = "LAPSIM_14DOF"

#: A run that has not written a heartbeat in this long is not running any more.
#: The heartbeat is written every HEARTBEAT_INTERVAL_S while the solver works, so
#: 90 s is eighteen missed beats: a restart or a dead process, not a slow lap.
STALE_HEARTBEAT_S = 90
HEARTBEAT_INTERVAL_S = 5.0

#: Statuses the client polls through, mapped to the words the page uses.
QUEUED_STATUSES = ("PENDING", "QUEUED", "RETRYING")
RUNNING_STATUSES = ("RUNNING",)
DONE_STATUSES = ("COMPLETED", "COMPLETED_VALID", "COMPLETED_WITH_WARNINGS")

#: Keep a reference to every running task so it is not garbage collected mid-solve.
_ACTIVE: Dict[str, asyncio.Task] = {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LapRunBusy(Exception):
    """Raised when the account already has as many lap runs in flight as its plan allows."""

    def __init__(self, running: int, allowed: int, active_job_id: Optional[str] = None) -> None:
        super().__init__(
            f"{running} of {allowed} lap runs are already in progress for this account."
        )
        self.running = running
        self.allowed = allowed
        self.active_job_id = active_job_id


async def active_runs(db: AsyncSession, user_id: uuid.UUID) -> list[JobRecord]:
    """Lap runs for this user that are still in flight."""
    result = await db.execute(
        select(JobRecord)
        .where(
            JobRecord.user_id == user_id,
            JobRecord.job_type == LAP_RUN_JOB_TYPE,
            JobRecord.status.in_(QUEUED_STATUSES + RUNNING_STATUSES),
            JobRecord.deleted_at.is_(None),
        )
        .order_by(JobRecord.started_at.asc())
    )
    return list(result.scalars().all())


async def submit(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    team_id: Optional[uuid.UUID],
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Dict[str, Any]],
    max_concurrent: int = 1,
) -> JobRecord:
    """Create the job row, start it, and return the row.

    ``max_concurrent`` is the account's own quota (``PLAN_QUOTAS[...].max_concurrent_jobs``).
    A second run past that quota is refused rather than queued silently: a queue
    the page cannot see the end of is a worse answer than a plain refusal.
    """
    in_flight = await active_runs(db, user_id)
    if len(in_flight) >= max_concurrent:
        raise LapRunBusy(len(in_flight), max_concurrent, str(in_flight[0].id))

    job = JobRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        team_id=team_id,
        job_type=LAP_RUN_JOB_TYPE,
        status="QUEUED",
        params=request_data,
        profile={"solver_mode": request_data.get("solver_mode")},
        started_at=_utcnow(),
        last_heartbeat=_utcnow(),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    start(job.id, request_data, solver)
    return job


def start(
    job_id: uuid.UUID,
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Dict[str, Any]],
) -> None:
    """Run the job in this process, after the HTTP response has been sent."""
    key = str(job_id)
    if key in _ACTIVE and not _ACTIVE[key].done():
        return
    task = asyncio.get_running_loop().create_task(_execute(job_id, request_data, solver))
    _ACTIVE[key] = task
    task.add_done_callback(lambda _t: _ACTIVE.pop(key, None))


async def _heartbeat(job_id: uuid.UUID) -> None:
    """Say the run is still alive, so a poller can tell a slow lap from a dead one."""
    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL_S)
        try:
            async with SessionLocal() as db:
                job = await db.get(JobRecord, job_id)
                if job is None or job.status not in RUNNING_STATUSES:
                    return
                job.last_heartbeat = _utcnow()
                await db.commit()
        except Exception:  # a missed beat is not fatal; the next one will land
            logger.warning("lapsim run %s: heartbeat write failed", job_id, exc_info=True)


async def _execute(
    job_id: uuid.UUID,
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Dict[str, Any]],
) -> None:
    beat: Optional[asyncio.Task] = None
    try:
        async with SessionLocal() as db:
            job = await db.get(JobRecord, job_id)
            if job is None:
                logger.error("lapsim run %s vanished before it started", job_id)
                return
            job.status = "RUNNING"
            job.started_at = _utcnow()
            job.last_heartbeat = _utcnow()
            await db.commit()

        beat = asyncio.create_task(_heartbeat(job_id))
        loop = asyncio.get_running_loop()
        payload = await loop.run_in_executor(None, solver, request_data)

        async with SessionLocal() as db:
            job = await db.get(JobRecord, job_id)
            if job is None:
                return
            job.status = "COMPLETED"
            job.result = payload
            job.error = None
            job.last_heartbeat = _utcnow()
            await db.commit()
        logger.info("lapsim run %s completed", job_id)
    except Exception as exc:
        # The solver's own words, never a generic "simulation failed": this text
        # is what the page shows, and it is the only honest account of the failure.
        detail = f"{type(exc).__name__}: {exc}"
        logger.error("lapsim run %s failed: %s", job_id, detail, exc_info=True)
        try:
            async with SessionLocal() as db:
                job = await db.get(JobRecord, job_id)
                if job is not None:
                    job.status = "FAILED"
                    job.error = detail
                    job.result = {"error_kind": "solver_error"}
                    job.last_heartbeat = _utcnow()
                    await db.commit()
        except Exception:
            logger.error("lapsim run %s: could not record the failure", job_id, exc_info=True)
    finally:
        if beat is not None:
            beat.cancel()


def public_status(job: JobRecord) -> Dict[str, Any]:
    """What the page is told about one run.

    Pure function of the row, so it can be tested without a database. The one
    piece of judgement in it: a run that is still marked RUNNING but whose
    heartbeat stopped is reported as failed, with the reason, instead of showing
    "running" forever.
    """
    status = job.status
    if status in RUNNING_STATUSES:
        beat = job.last_heartbeat
        if beat is not None:
            # Postgres hands back an aware datetime for a timestamptz column;
            # SQLite (the test database) hands back a naive one. Both are UTC.
            if beat.tzinfo is None:
                beat = beat.replace(tzinfo=timezone.utc)
            age = (_utcnow() - beat).total_seconds()
            if age > STALE_HEARTBEAT_S:
                return {
                    "run_id": str(job.id),
                    "status": "failed",
                    "error": (
                        "The API instance stopped while this run was in progress: no heartbeat for "
                        f"{int(age)} s. The solver's result was lost with the process and nothing was kept."
                    ),
                    "error_kind": "instance_stopped",
                    "elapsed_s": age,
                }
        return {"run_id": str(job.id), "status": "running"}
    if status in QUEUED_STATUSES:
        return {"run_id": str(job.id), "status": "queued"}
    if status in DONE_STATUSES:
        result = job.result if isinstance(job.result, dict) else None
        return {"run_id": str(job.id), "status": "completed", "payload": result}
    # FAILED, FAILED_*, TIMEOUT, CANCELED: the API's own record of what happened.
    kind = None
    if isinstance(job.result, dict):
        kind = job.result.get("error_kind")
    return {
        "run_id": str(job.id),
        "status": "failed",
        "error": job.error or f"The run ended in state {status} without a recorded error.",
        "error_kind": kind or "run_failed",
    }


async def read_status(db: AsyncSession, user_id: uuid.UUID, run_id: uuid.UUID) -> Optional[Dict[str, Any]]:
    """The polled view of one run, or None when this user has no such run."""
    job = await db.get(JobRecord, run_id)
    if job is None or job.job_type != LAP_RUN_JOB_TYPE:
        return None
    if job.user_id is not None and job.user_id != user_id:
        return None
    return public_status(job)


async def count_runs(db: AsyncSession, user_id: uuid.UUID) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(JobRecord)
        .where(JobRecord.user_id == user_id, JobRecord.job_type == LAP_RUN_JOB_TYPE)
    )
    return int(result.scalar() or 0)
