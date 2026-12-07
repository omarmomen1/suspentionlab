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

#: How many times one run may be started. A run whose process died is restarted
#: once automatically; if the second attempt dies the same way the run is failed
#: rather than restarted again, so a request that kills the process cannot turn
#: into an endless loop of restarts.
MAX_ATTEMPTS = 2

#: What the customer is told when infrastructure ate the run and it was not
#: restarted: what happened, that it was not their doing, and what we did about it.
INSTANCE_STOPPED_MESSAGE = (
    "Our server restarted while this run was solving and the result was lost. "
    "That was our fault, not your inputs, and this run was not counted against your quota. "
    "Press Run Solver to run it again."
)

#: What the page is told while a stopped run is being restarted for the customer.
RETRY_NOTE = (
    "Our server restarted while this run was solving. It is being retried automatically "
    "(attempt {attempt} of {total}) and nothing extra is counted against your quota."
)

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
    """Lap runs for this user that are still in flight.

    A row whose heartbeat stopped is NOT in flight, whatever its status column
    still says: its process is gone, so counting it would let a dead run hold the
    account's only concurrency slot forever. ``settle_stale_runs`` writes the
    transition; this function never counts a stale row as live either way.
    """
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
    return [job for job in result.scalars().all() if not is_stale(job)]


async def settle_stale_runs(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    solver: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    restart: Optional[Callable[[uuid.UUID, Dict[str, Any], Callable], None]] = None,
) -> list[JobRecord]:
    """Persist what happens to this user's runs whose process died.

    Called before the in-flight count, so a run that was reported dead to the
    customer is never left occupying a slot it cannot use. Each row is restarted
    once or failed with its charge returned, by the same decision the poll uses.
    """
    result = await db.execute(
        select(JobRecord)
        .where(
            JobRecord.user_id == user_id,
            JobRecord.job_type == LAP_RUN_JOB_TYPE,
            JobRecord.status.in_(QUEUED_STATUSES + RUNNING_STATUSES),
            JobRecord.deleted_at.is_(None),
        )
    )
    settled: list[JobRecord] = []
    for job in result.scalars().all():
        if is_stale(job):
            settled.append(await _settle_stopped_run(db, job, solver=solver, restart=restart))
    return settled


async def submit(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    team_id: Optional[uuid.UUID],
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Dict[str, Any]],
    max_concurrent: int = 1,
    trial_charge: Optional[Dict[str, Any]] = None,
) -> JobRecord:
    """Create the job row, start it, and return the row.

    ``max_concurrent`` is the account's own quota (``PLAN_QUOTAS[...].max_concurrent_jobs``).
    A second run past that quota is refused rather than queued silently: a queue
    the page cannot see the end of is a worse answer than a plain refusal.
    """
    # A run whose process died must not hold a slot: settle it before counting, so
    # the number below counts runs that are actually running.
    await settle_stale_runs(db, user_id, solver=solver)

    in_flight = await active_runs(db, user_id)
    if len(in_flight) >= max_concurrent:
        raise LapRunBusy(len(in_flight), max_concurrent, str(in_flight[0].id))
    profile: Dict[str, Any] = {"solver_mode": request_data.get("solver_mode")}
    if trial_charge:
        # Remember what this run cost the customer, so a run the infrastructure
        # destroyed can give it back without guessing from the account's state now.
        profile["trial_charge"] = trial_charge

    job = JobRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        team_id=team_id,
        job_type=LAP_RUN_JOB_TYPE,
        status="QUEUED",
        params=request_data,
        profile=profile,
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


def _heartbeat_age_s(job: JobRecord) -> Optional[float]:
    """Seconds since this row's last heartbeat, or None when it has none."""
    beat = job.last_heartbeat
    if beat is None:
        return None
    # Postgres hands back an aware datetime for a timestamptz column; SQLite
    # (the test database) hands back a naive one. Both are UTC.
    if beat.tzinfo is None:
        beat = beat.replace(tzinfo=timezone.utc)
    return (_utcnow() - beat).total_seconds()


def is_stale(job: JobRecord) -> bool:
    """True when the row claims to be running but its process stopped writing beats."""
    if job.status not in RUNNING_STATUSES:
        return False
    age = _heartbeat_age_s(job)
    return age is not None and age > STALE_HEARTBEAT_S


def stopped_run_decision(job: JobRecord) -> Dict[str, Any]:
    """What to do about a run whose heartbeat stopped.

    Pure function of the row. A run that is not stale gets no action; a stale run
    with an attempt left is restarted; a stale run that has already used its
    attempts is failed and its charge given back. Bounded by MAX_ATTEMPTS, so a
    request that kills the process twice is never restarted a third time.
    """
    if not is_stale(job):
        return {"action": "none"}
    used = int(getattr(job, "retry_count", 0) or 0)
    if used + 1 < MAX_ATTEMPTS:
        attempt = used + 2  # the attempt this run is about to make
        return {
            "action": "retry",
            "attempt": attempt,
            "attempts_allowed": MAX_ATTEMPTS,
            "note": RETRY_NOTE.format(attempt=attempt, total=MAX_ATTEMPTS),
        }
    return {
        "action": "fail",
        "attempts": used + 1,
        "attempts_allowed": MAX_ATTEMPTS,
        "error": INSTANCE_STOPPED_MESSAGE,
        "error_kind": "instance_stopped",
    }


def public_status(job: JobRecord) -> Dict[str, Any]:
    """What the page is told about one run.

    Pure function of the row, so it can be tested without a database. The one
    piece of judgement in it: a run that is still marked RUNNING but whose
    heartbeat stopped is never shown as "running" forever. What is done about it
    (one automatic restart, then an honest failure with the charge returned) is
    decided by ``stopped_run_decision`` and applied by ``read_status``; this
    function only reports the row it is given.
    """
    status = job.status
    if status in RUNNING_STATUSES:
        age = _heartbeat_age_s(job)
        if age is not None and age > STALE_HEARTBEAT_S:
            return {
                "run_id": str(job.id),
                "status": "failed",
                "error": INSTANCE_STOPPED_MESSAGE,
                "error_kind": "instance_stopped",
                "elapsed_s": age,
            }
        return {"run_id": str(job.id), "status": "running"}
    if status in QUEUED_STATUSES:
        view: Dict[str, Any] = {"run_id": str(job.id), "status": "queued"}
        retried = int(getattr(job, "retry_count", 0) or 0)
        if retried > 0:
            # A restart the customer did not ask for must be visible, not silent.
            view["attempt"] = retried + 1
            view["attempts_allowed"] = MAX_ATTEMPTS
            view["note"] = RETRY_NOTE.format(attempt=retried + 1, total=MAX_ATTEMPTS)
        return view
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


async def _refund_trial_run(db: AsyncSession, job: JobRecord) -> bool:
    """Give back the trial run this job consumed, once.

    Only runs that were charged at submit carry a ``trial_charge`` on the row, so
    a run from a paid plan is not touched (it is not metered per run on this
    route at all). The refund is idempotent on the row itself: a run that has
    already been refunded is not refunded again, whatever path reaches this.
    Returns True when a trial counter was actually decremented.
    """
    result = job.result if isinstance(job.result, dict) else {}
    if result.get("refunded") is True:
        return False
    profile = job.profile if isinstance(job.profile, dict) else {}
    charge = profile.get("trial_charge")
    if not isinstance(charge, dict):
        return False
    try:
        from suspensionlab.backend.services.trial_service import TrialService

        trial = await TrialService.get_trial_for_user(
            db,
            user_id=charge.get("user_id"),
            organization_id=charge.get("organization_id"),
        )
        if trial is None:
            return False
        used = int(getattr(trial, "simulation_run_count", 0) or 0)
        trial.simulation_run_count = max(0, used - int(charge.get("runs", 1) or 1))
        await db.commit()
        return True
    except Exception:
        # A refund that fails must not turn a lost run into a broken poll.
        logger.error("lapsim run %s: trial refund failed", job.id, exc_info=True)
        return False


async def _settle_stopped_run(
    db: AsyncSession,
    job: JobRecord,
    *,
    solver: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    restart: Optional[Callable[[uuid.UUID, Dict[str, Any], Callable], None]] = None,
) -> JobRecord:
    """Apply ``stopped_run_decision`` to a row whose heartbeat stopped.

    The row is re-read under a lock, because two pollers can land on two uvicorn
    workers at the same moment and only one of them may restart the run.
    """
    locked = await db.get(JobRecord, job.id, with_for_update=True)
    if locked is None:
        return job
    decision = stopped_run_decision(locked)
    if decision["action"] == "none":
        await db.commit()  # release the lock; nothing to change
        return locked

    if decision["action"] == "retry":
        locked.retry_count = int(getattr(locked, "retry_count", 0) or 0) + 1
        locked.retry_reason = "instance_stopped"
        locked.status = "QUEUED"
        locked.error = None
        locked.last_heartbeat = _utcnow()
        await db.commit()
        await db.refresh(locked)
        try:
            launch = restart or start
            launch(locked.id, dict(locked.params or {}), solver or _solver_from_routes())
        except Exception:
            # The restart could not be started; say so on the row rather than
            # leaving the page polling a run that will never move.
            logger.error("lapsim run %s: restart failed", locked.id, exc_info=True)
            locked.status = "FAILED"
            locked.error = INSTANCE_STOPPED_MESSAGE
            locked.result = {
                "error_kind": "instance_stopped",
                "attempts": locked.retry_count + 1,
                "restarted": False,
            }
            await db.commit()
            refunded = await _refund_trial_run(db, locked)
            if refunded:
                locked.result = {**locked.result, "charged": False, "refunded": True}
                await db.commit()
        logger.info("lapsim run %s: restarting after an instance stop", locked.id)
        return locked

    locked.status = "FAILED"
    locked.error = decision["error"]
    locked.result = {
        "error_kind": decision["error_kind"],
        "attempts": decision["attempts"],
    }
    await db.commit()
    refunded = await _refund_trial_run(db, locked)
    if refunded:
        # Record that the customer got the run back, so the row explains itself.
        locked.result = {**locked.result, "charged": False, "refunded": True}
        await db.commit()
    logger.warning("lapsim run %s: failed after an instance stop, refunded=%s", locked.id, refunded)
    return locked


def _solver_from_routes() -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """The 14-DOF solver, imported where it lives.

    Imported inside the function so this service does not import the route module
    at load time (the route imports this one).
    """
    from suspensionlab.backend.api.routes.lap_sim_routes import _solve_dynamic_lap_payload

    return _solve_dynamic_lap_payload


async def read_status(
    db: AsyncSession,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    solver: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    restart: Optional[Callable[[uuid.UUID, Dict[str, Any], Callable], None]] = None,
) -> Optional[Dict[str, Any]]:
    """The polled view of one run, or None when this user has no such run.

    A run whose heartbeat stopped is settled before the page sees it: restarted
    once when an attempt is left, otherwise failed with the honest message and
    its trial run given back.
    """
    job = await db.get(JobRecord, run_id)
    if job is None or job.job_type != LAP_RUN_JOB_TYPE:
        return None
    if job.user_id is not None and job.user_id != user_id:
        return None
    if is_stale(job):
        job = await _settle_stopped_run(db, job, solver=solver, restart=restart)
    return public_status(job)


async def count_runs(db: AsyncSession, user_id: uuid.UUID) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(JobRecord)
        .where(JobRecord.user_id == user_id, JobRecord.job_type == LAP_RUN_JOB_TYPE)
    )
    return int(result.scalar() or 0)
