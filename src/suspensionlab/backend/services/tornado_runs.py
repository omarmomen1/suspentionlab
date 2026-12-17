"""
backend/services/tornado_runs.py
================================
Submit-then-poll execution for the sensitivity tornado, and the one place the
tornado is billed.

Why this exists
---------------
``POST /api/v1/sensitivity`` held one HTTP request open for the whole sweep:
thirteen quarter-car solves, measured at 23.7 s in production
(``core/inline_leases.py``), against a studio rewrite proxy that gives up at
30 s (Next's ``experimental.proxyTimeout`` default; HTTP 500, text/plain, 21
bytes, measured at 30.46 s on 2026-12-06). The solver finished, the client was
handed an error, and the answer was discarded in transport. The trial run was
already spent, because the gate charged it in the dependency's exit code, after
the response had been sent.

What this module changes
------------------------
- The run is a row in the ``jobs`` table plus a task in the API process, the
  same transport the 14-DOF lap uses (``services/lapsim_runs.py``, #271). The
  submit answers 202 with the run id and the page polls
  ``GET /api/v1/sensitivity/runs/{run_id}``.
- The run id is the client's key. A retry that presents the same id joins the
  run that already exists instead of opening and paying for a second one. The
  failure being fixed is a dropped connection, so the retry that follows it must
  not cost the customer anything.
- The trial run is charged by the poll that hands the answer over, once, and not
  by the request that started the work. A solve the infrastructure dropped before
  the client received anything costs nothing; a solve that completed costs
  exactly one run however many times the client retries or polls.

What this module does NOT do
----------------------------
- It does not change the solver or any number it produces: it calls the same
  ``run_tornado_solve`` the synchronous path calls.
- It does not claim a run succeeded. COMPLETED only when the solver returned a
  payload; anything else is FAILED with the exception's own words.
- It does not hide a dead run. A run whose heartbeat stopped (instance restart,
  process death) is failed with that reason and charged nothing, rather than
  reported as running forever.
- It does not meter a paid plan per answer. The monthly meter is charged at
  admission by the gate on the submit route, the same as every other solve route.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.trial_run import TrialRun
from suspensionlab.backend.services.lapsim_runs import (
    HEARTBEAT_INTERVAL_S,
    is_stale,
)

logger = logging.getLogger(__name__)

#: What this run is, in the jobs table. Distinct from the lap job type so the two
#: transports never count each other's runs.
TORNADO_JOB_TYPE = "SENSITIVITY_TORNADO"

#: How many times one run id may be started. A run whose process died is restarted
#: once by a retry that presents the same id; past that the run is failed, so a
#: request that kills the process cannot turn into an endless loop of restarts.
MAX_ATTEMPTS = 3

#: What the customer is told when the infrastructure ate the run. It says what
#: happened, that it was not their doing, and that it cost them nothing.
INSTANCE_STOPPED_MESSAGE = (
    "Our server restarted while this solve was running and the answer was lost. "
    "That was our fault, not your inputs, and this run was not counted against your quota. "
    "Press Run to solve it again."
)

#: What the page is told when a retry is restarting a run the infrastructure killed.
RETRY_NOTE = (
    "This solve was interrupted when our server restarted. It is running again "
    "(attempt {attempt} of {total}) and nothing extra is counted against your quota."
)

QUEUED_STATUSES = ("PENDING", "QUEUED", "RETRYING")
RUNNING_STATUSES = ("RUNNING",)
DONE_STATUSES = ("COMPLETED", "COMPLETED_VALID", "COMPLETED_WITH_WARNINGS")

#: Keep a reference to every running task so it is not garbage collected mid-solve.
_ACTIVE: Dict[str, asyncio.Task] = {}


class RunIdNotMine(Exception):
    """Raised when a presented run id is not a run this account opened."""


class TornadoRunBusy(Exception):
    """Raised when the account already has as many tornado runs in flight as it may."""

    def __init__(self, running: int, allowed: int, active_run_id: Optional[str] = None) -> None:
        super().__init__(
            f"{running} of {allowed} sensitivity runs are already in progress for this account. "
            "Poll the run that is in flight instead of starting another."
        )
        self.running = running
        self.allowed = allowed
        self.active_run_id = active_run_id


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_or_none(value: Any) -> Optional[uuid.UUID]:
    if value is None or value == "":
        return None
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise RunIdNotMine("This run id is not one this account opened.")


async def active_runs(db: AsyncSession, user_id: uuid.UUID) -> List[JobRecord]:
    """This account's tornado runs that are still in flight.

    A row whose heartbeat stopped is not in flight whatever its status column
    still says: its process is gone, so counting it would let a dead run hold the
    account's only slot forever. The poll writes that transition; this function
    never counts a stale row as live either way.
    """
    result = await db.execute(
        select(JobRecord)
        .where(
            JobRecord.user_id == user_id,
            JobRecord.job_type == TORNADO_JOB_TYPE,
            JobRecord.status.in_(QUEUED_STATUSES + RUNNING_STATUSES),
            JobRecord.deleted_at.is_(None),
        )
        .order_by(JobRecord.started_at.asc())
    )
    return [job for job in result.scalars().all() if not is_stale(job)]


async def submit(
    db: AsyncSession,
    *,
    user: Any,
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Any],
    run_id: Optional[uuid.UUID] = None,
    max_concurrent: int = 1,
) -> JobRecord:
    """Open a run, or join the one this account already opened under this id.

    ``run_id`` is the client's key. Presented again, it returns the same run: a
    retry after a dropped connection joins the solve that is already running (or
    the answer that is already stored) instead of paying for a second one. The
    stored inputs win over the ones in a retry, because they are what the run was
    opened for.

    ``max_concurrent`` is the account's own quota
    (``PLAN_QUOTAS[...].max_concurrent_jobs``). A run past that quota is refused
    with the id of the run already in flight rather than queued invisibly.
    """
    user_id = _uuid_or_none(getattr(user, "user_id", None))
    if user_id is None:
        raise RunIdNotMine("This run id is not one this account opened.")
    team_id = _uuid_or_none(getattr(user, "team_id", None))

    job: Optional[JobRecord] = None
    if run_id is not None:
        job = await db.get(JobRecord, run_id)
        if job is not None and (
            job.job_type != TORNADO_JOB_TYPE
            or (job.user_id is not None and job.user_id != user_id)
        ):
            raise RunIdNotMine("This run id is not one this account opened.")
        # The trial unit is keyed on the same id, so a foreign one must be refused
        # before it can be charged to its owner.
        unit = await db.get(TrialRun, run_id)
        if unit is not None and str(unit.user_id) != str(user_id):
            raise RunIdNotMine("This run id is not one this account opened.")

    in_flight = [row for row in await active_runs(db, user_id) if job is None or row.id != job.id]
    if len(in_flight) >= max_concurrent:
        raise TornadoRunBusy(len(in_flight), max_concurrent, str(in_flight[0].id))

    if job is None:
        job = JobRecord(
            id=run_id or uuid.uuid4(),
            user_id=user_id,
            team_id=team_id,
            job_type=TORNADO_JOB_TYPE,
            status="QUEUED",
            params=request_data,
            profile={"attempt": 1},
            started_at=_utcnow(),
            last_heartbeat=_utcnow(),
        )
        db.add(job)
        await _open_trial_unit(db, user, job.id)
        await db.commit()
        await db.refresh(job)
        start(job.id, dict(request_data), solver)
        logger.info("tornado run %s queued", job.id)
        return job

    if job.status in DONE_STATUSES:
        # Nothing to start: the poll hands over the stored answer, and the poll is
        # what bills it. A retry of a finished run costs nothing.
        return job

    if job.status in QUEUED_STATUSES + RUNNING_STATUSES and not is_stale(job):
        start(job.id, dict(job.params or {}), solver)  # no-op when it is already running here
        return job

    used = int(job.retry_count or 0)
    if used + 1 >= MAX_ATTEMPTS:
        if is_stale(job):
            job = await _fail_stopped(db, job)
        return job

    stopped = is_stale(job)
    job.retry_count = used + 1
    job.retry_reason = "instance_stopped" if stopped else "retry_requested"
    job.status = "QUEUED"
    job.error = None
    job.result = None
    job.last_heartbeat = _utcnow()
    await db.commit()
    await db.refresh(job)
    start(job.id, dict(job.params or {}), solver)
    logger.info("tornado run %s restarted (attempt %s)", job.id, job.retry_count + 1)
    return job


async def _open_trial_unit(db: AsyncSession, user: Any, run_id: uuid.UUID) -> None:
    """Open the trial unit this run will be charged to, keyed on the run id.

    Opened at submit and charged at delivery, so ``charged_at`` on this row is the
    switch that makes the charge happen exactly once however many polls arrive.
    A paid account has no trial unit: it is metered at admission by the gate.
    """
    if not getattr(user, "is_trial", False):
        return
    existing = await db.get(TrialRun, run_id)
    if existing is not None:
        return
    db.add(TrialRun(id=run_id, user_id=str(getattr(user, "user_id", "")), action="simulate", calls=1))


def start(
    job_id: uuid.UUID,
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Any],
) -> None:
    """Run the solve in this process, after the HTTP response has been sent."""
    key = str(job_id)
    running = _ACTIVE.get(key)
    if running is not None and not running.done():
        return
    task = asyncio.get_running_loop().create_task(_execute(job_id, request_data, solver))
    _ACTIVE[key] = task
    task.add_done_callback(lambda _t: _ACTIVE.pop(key, None))


async def _heartbeat(job_id: uuid.UUID) -> None:
    """Say the run is still alive, so a poller can tell a slow solve from a dead one."""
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
            logger.warning("tornado run %s: heartbeat write failed", job_id, exc_info=True)


async def _execute(
    job_id: uuid.UUID,
    request_data: Dict[str, Any],
    solver: Callable[[Dict[str, Any]], Any],
) -> None:
    beat: Optional[asyncio.Task] = None
    try:
        async with SessionLocal() as db:
            job = await db.get(JobRecord, job_id)
            if job is None:
                logger.error("tornado run %s vanished before it started", job_id)
                return
            job.status = "RUNNING"
            job.started_at = _utcnow()
            job.last_heartbeat = _utcnow()
            await db.commit()

        beat = asyncio.create_task(_heartbeat(job_id))
        if inspect.iscoroutinefunction(solver):
            payload = await solver(request_data)
        else:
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
        logger.info("tornado run %s completed", job_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        # The solver's own words, never a generic "simulation failed": this text is
        # what the page shows, and it is the only honest account of the failure.
        detail = f"{type(exc).__name__}: {exc}"
        logger.error("tornado run %s failed: %s", job_id, detail, exc_info=True)
        try:
            async with SessionLocal() as db:
                job = await db.get(JobRecord, job_id)
                if job is not None:
                    job.status = "FAILED"
                    job.error = detail
                    job.result = {"error_kind": "solver_error", "charged": False}
                    job.last_heartbeat = _utcnow()
                    await db.commit()
        except Exception:
            logger.error("tornado run %s: could not record the failure", job_id, exc_info=True)
    finally:
        if beat is not None:
            beat.cancel()


async def _fail_stopped(db: AsyncSession, job: JobRecord) -> JobRecord:
    """Record a run whose process stopped, once, and charge nothing for it."""
    locked = await db.get(JobRecord, job.id, with_for_update=True)
    if locked is None:
        return job
    if not is_stale(locked):
        await db.commit()  # release the lock; nothing to change
        return locked
    locked.status = "FAILED"
    locked.error = INSTANCE_STOPPED_MESSAGE
    locked.result = {
        "error_kind": "instance_stopped",
        "attempts": int(locked.retry_count or 0) + 1,
        "charged": False,
    }
    await db.commit()
    await db.refresh(locked)
    logger.warning("tornado run %s stopped without finishing; nothing charged", locked.id)
    return locked


def public_status(job: JobRecord) -> Dict[str, Any]:
    """What the page is told about one run. Pure function of the row."""
    status = job.status
    attempt = int(job.retry_count or 0) + 1
    if status in RUNNING_STATUSES:
        if is_stale(job):
            return {
                "run_id": str(job.id),
                "status": "failed",
                "error": INSTANCE_STOPPED_MESSAGE,
                "error_kind": "instance_stopped",
                "attempt": attempt,
            }
        view: Dict[str, Any] = {"run_id": str(job.id), "status": "running", "attempt": attempt}
        if attempt > 1:
            view["note"] = RETRY_NOTE.format(attempt=attempt, total=MAX_ATTEMPTS)
        return view
    if status in QUEUED_STATUSES:
        view = {"run_id": str(job.id), "status": "queued", "attempt": attempt}
        if attempt > 1:
            view["note"] = RETRY_NOTE.format(attempt=attempt, total=MAX_ATTEMPTS)
        return view
    if status in DONE_STATUSES:
        result = job.result if isinstance(job.result, dict) else None
        return {"run_id": str(job.id), "status": "completed", "payload": result, "attempt": attempt}
    kind = None
    if isinstance(job.result, dict):
        kind = job.result.get("error_kind")
    return {
        "run_id": str(job.id),
        "status": "failed",
        "error": job.error or f"The run ended in state {status} without a recorded error.",
        "error_kind": kind or "run_failed",
        "attempt": attempt,
    }


async def charge_delivery(db: AsyncSession, user: Any, job: JobRecord) -> bool:
    """Charge this run's trial unit, at most once, when its answer is handed over.

    The switch is ``charged_at`` on the unit row, set by a single conditional
    UPDATE, so two polls landing on two workers still bill one run. Returns True
    when this call recorded the charge, False when it was already recorded (or
    there is no trial to charge).
    """
    if not getattr(user, "is_trial", False):
        return False
    from suspensionlab.backend.services.trial_service import TrialService

    unit = await db.get(TrialRun, job.id)
    if unit is not None and str(unit.user_id) != str(getattr(user, "user_id", "")):
        logger.error(
            "tornado run %s: trial unit belongs to another account; not charging", job.id
        )
        return False
    if unit is None:
        # The submit died before it could open the unit. Open it now, keyed on the
        # same id, so the at-most-once switch still applies to every later poll.
        unit = TrialRun(
            id=job.id,
            user_id=str(getattr(user, "user_id", "")),
            action="simulate",
            calls=1,
        )
        db.add(unit)
        try:
            await db.commit()
        except Exception:
            await db.rollback()
            unit = await db.get(TrialRun, job.id)
            if unit is None:
                raise
    charged = await TrialService.charge_run_once(db, user, unit, action="simulate")
    if charged:
        logger.info("tornado run %s delivered; one trial run charged", job.id)
    return charged


async def read_status(
    db: AsyncSession,
    *,
    user: Any,
    run_id: uuid.UUID,
    charge: bool = True,
) -> Optional[Dict[str, Any]]:
    """The polled view of one run, or None when this account has no such run.

    A run whose heartbeat stopped is settled before the page sees it, and a run
    that has an answer charges its trial unit exactly once, here, where the answer
    is actually handed over.
    """
    user_id = _uuid_or_none(getattr(user, "user_id", None))
    job = await db.get(JobRecord, run_id)
    if job is None or job.job_type != TORNADO_JOB_TYPE:
        return None
    if job.user_id is not None and job.user_id != user_id:
        return None
    if is_stale(job):
        job = await _fail_stopped(db, job)
    view = public_status(job)
    if charge and view["status"] == "completed":
        view["charged"] = await charge_delivery(db, user, job)
    return view
