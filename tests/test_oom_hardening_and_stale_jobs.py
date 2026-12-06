"""
tests/test_oom_hardening_and_stale_jobs.py
==========================================
The 2026-12-06 production incident, as tests.

What happened: POST /api/v1/simulate/sweep with the default 20x20 grid ran
in-process on the 512 MB instance and was killed by the OOM killer 10 s in
("Instance failed: ran out of memory (used over 512MB)"). The client got a 502
with an empty body and the whole API was down for ~70 s. The process never
reached its own completion handler, so the job row it had written stayed
RUNNING — and that row then counted against the account's single concurrency
slot forever, on every later request and across a redeploy.

Four properties are proven here:

1. The sweep's payload does not change when it is evaluated in column chunks.
2. The sweep's working set is bounded by the chunk, not by grid_res.
3. A sweep that cannot fit the instance is refused with a message that names
   the limit, before any job record or solver call exists.
4. A job row left RUNNING (or CANCEL_REQUESTED) by a dead process stops holding
   the concurrency slot, while a live one still does.
"""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes.simulate import sweep as sweep_route
from suspensionlab.backend.api.routes.simulate.sweep import (
    SWEEP_CHUNK_COLUMNS,
    SWEEP_MB_PER_COLUMN,
    _sweep_metrics_in_chunks,
    _sweep_metrics_vectorized,
    assert_sweep_fits,
    perform_sweep_sync,
)
from suspensionlab.backend.core import memory_budget
from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile
from suspensionlab.shared.models import SweepRequest


def _payload(grid_res: int) -> dict:
    return SweepRequest(
        var_x="Spring Rate (ks)",
        var_y="Damping (c)",
        objective="Ride Comfort (ISO RMS)",
        grid_res=grid_res,
    ).model_dump()


# ── 1. The answers do not change ─────────────────────────────────────────────


def test_chunked_metrics_match_whole_grid_exactly():
    """Column chunks must not perturb a single digit: the integrator is per-column."""
    params = []
    for i in range(7):
        p = QuarterCarParams()
        p.k_s = 18000.0 + 4000.0 * i
        params.append(p)
    profile = RoadProfile(profile_type="step", amplitude=0.05)

    whole = _sweep_metrics_vectorized(params, profile)
    for chunk in (1, 2, 3, SWEEP_CHUNK_COLUMNS):
        chunked = _sweep_metrics_in_chunks(params, profile, chunk_columns=chunk)
        assert chunked == whole, f"chunk_columns={chunk} changed the metrics"


def test_perform_sweep_sync_payload_identical_before_and_after_chunking(monkeypatch):
    """The route's payload is byte-identical to the pre-fix whole-grid evaluation."""
    payload = _payload(6)

    after = perform_sweep_sync(payload)

    # Reproduce the pre-fix behaviour: one call with the whole grid.
    calls = []
    original = sweep_route._sweep_metrics_vectorized

    def whole_grid_only(param_sets, profile, t_eval_dt=0.001):
        calls.append(len(param_sets))
        return original(param_sets, profile, t_eval_dt)

    monkeypatch.setattr(sweep_route, "_sweep_metrics_vectorized", whole_grid_only)
    monkeypatch.setattr(sweep_route, "_sweep_metrics_in_chunks",
                        lambda p, prof, chunk_columns=None: whole_grid_only(p, prof))
    before = perform_sweep_sync(payload)

    assert after == before
    assert calls == [36]


def test_sweep_is_evaluated_in_bounded_chunks(monkeypatch):
    """A large grid is never handed to the integrator in one stack."""
    sizes = []
    original = sweep_route._sweep_metrics_vectorized

    def spy(param_sets, profile, t_eval_dt=0.001):
        sizes.append(len(param_sets))
        return original(param_sets, profile, t_eval_dt)

    monkeypatch.setattr(sweep_route, "_sweep_metrics_vectorized", spy)
    perform_sweep_sync(_payload(10))

    assert sizes, "the sweep never reached the integrator"
    assert max(sizes) <= SWEEP_CHUNK_COLUMNS
    assert sum(sizes) == 100


# ── 2. A request that cannot fit is refused, not fatal ───────────────────────


def _instance_at(monkeypatch, total_mb: float, used_mb: float):
    monkeypatch.setattr(memory_budget, "instance_memory_mb", lambda: total_mb)
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: used_mb)


def test_sweep_refused_when_instance_has_no_room(monkeypatch):
    """The message names the limit and what to reduce; nothing is allocated."""
    _instance_at(monkeypatch, total_mb=512.0, used_mb=512.0 - memory_budget.RESERVE_MB)

    with pytest.raises(HTTPException) as exc:
        assert_sweep_fits(25)

    assert exc.value.status_code == 413
    detail = exc.value.detail
    assert "512 MB" in detail
    assert "grid_res" in detail
    assert "Nothing was run" in detail


def test_sweep_allowed_when_instance_has_room(monkeypatch):
    _instance_at(monkeypatch, total_mb=512.0, used_mb=300.0)
    # 128 columns x 0.55 MB = 70 MB, well inside 512 - 300 - 96.
    assert_sweep_fits(25)


def test_chunk_shrinks_when_the_instance_is_busy(monkeypatch):
    """A loaded instance gets a smaller chunk, not a refusal, and the same answers."""
    _instance_at(monkeypatch, total_mb=512.0, used_mb=512.0 - memory_budget.RESERVE_MB - 40.0)

    assert sweep_route._sweep_chunk_columns(625) == int(40.0 / SWEEP_MB_PER_COLUMN)
    assert sweep_route._sweep_chunk_columns(625) < SWEEP_CHUNK_COLUMNS

    params = []
    for i in range(5):
        p = QuarterCarParams()
        p.k_s = 20000.0 + 3000.0 * i
        params.append(p)
    profile = RoadProfile(profile_type="step", amplitude=0.05)
    assert _sweep_metrics_in_chunks(params, profile) == _sweep_metrics_vectorized(params, profile)


@pytest.mark.asyncio
async def test_sweep_route_refuses_before_creating_a_job(monkeypatch):
    """The guard runs before the job record: a 413 cannot leave a row behind."""
    _instance_at(monkeypatch, total_mb=512.0, used_mb=512.0 - memory_budget.RESERVE_MB)

    payload = SweepRequest(
        var_x="Spring Rate (ks)", var_y="Damping (c)",
        objective="Ride Comfort (ISO RMS)", grid_res=20,
    )
    user = SimpleNamespace(user_id=str(uuid.uuid4()), plan="FREE")

    # db=None on purpose: the guard must raise before anything touches the session.
    with pytest.raises(HTTPException) as exc:
        await sweep_route.simulate_sweep(payload=payload, user=user, db=None)

    assert exc.value.status_code == 413


def test_chunk_figure_is_the_measured_one():
    """Guard the constant the refusal is computed from."""
    assert SWEEP_CHUNK_COLUMNS == 128
    # Measured 0.46-0.52 MB per column; the constant is rounded up, not down.
    assert 0.4 <= SWEEP_MB_PER_COLUMN <= 0.6


# ── 3. A dead process must not hold the concurrency slot ─────────────────────


@pytest.fixture
async def concurrency_user():
    from suspensionlab.backend.database.core import SessionLocal
    from suspensionlab.backend.database.models.user import User
    from suspensionlab.backend.security.jwt_utils import hash_password
    from suspensionlab.shared.models import PlanTier

    user_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(User(
            id=user_id,
            email=f"oom_{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("OomTest!123"),
            name="OOM Test",
            plan=PlanTier.FREE,
            onboarding_complete=True,
        ))
        await db.commit()
    return user_id


async def _add_job(user_id, *, status: str, age_seconds: int) -> uuid.UUID:
    from suspensionlab.backend.database.core import SessionLocal
    from suspensionlab.backend.database.models.job import JobRecord

    stamp = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
    job_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(JobRecord(
            id=job_id,
            user_id=user_id,
            job_type="SWEEP_QUARTER",
            status=status,
            params={},
            profile={},
            started_at=stamp,
            last_heartbeat=stamp,
        ))
        await db.commit()
    return job_id


async def _status_of(job_id) -> str:
    from sqlalchemy import select
    from suspensionlab.backend.database.core import SessionLocal
    from suspensionlab.backend.database.models.job import JobRecord

    async with SessionLocal() as db:
        row = (await db.execute(select(JobRecord).where(JobRecord.id == job_id))).scalars().first()
        return row.status


@pytest.mark.asyncio
async def test_stale_running_job_does_not_block_a_new_run(concurrency_user):
    """The record the 16:31Z OOM kill left behind must not lock the account."""
    from suspensionlab.backend.core.compute_governance import (
        STALE_JOB_SECONDS,
        assert_user_concurrency,
    )
    from suspensionlab.backend.database.core import SessionLocal

    job_id = await _add_job(concurrency_user, status="RUNNING", age_seconds=STALE_JOB_SECONDS + 60)

    async with SessionLocal() as db:
        await assert_user_concurrency(db, str(concurrency_user), "FREE")

    # And the record is cleaned up, not merely ignored.
    assert await _status_of(job_id) == "TIMEOUT"


@pytest.mark.asyncio
async def test_fresh_running_job_still_blocks(concurrency_user):
    """A job that is actually running keeps its slot."""
    from suspensionlab.backend.core.compute_governance import assert_user_concurrency
    from suspensionlab.backend.database.core import SessionLocal

    job_id = await _add_job(concurrency_user, status="RUNNING", age_seconds=5)

    async with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc:
            await assert_user_concurrency(db, str(concurrency_user), "FREE")

    assert exc.value.status_code == 429
    assert "1 running" in exc.value.detail
    assert await _status_of(job_id) == "RUNNING"


@pytest.mark.asyncio
async def test_stale_cancel_requested_row_is_reaped(concurrency_user):
    """A cancel signal nobody will ever consume is a zombie of its own."""
    from suspensionlab.backend.core.compute_governance import (
        STALE_JOB_SECONDS,
        assert_user_concurrency,
    )
    from suspensionlab.backend.database.core import SessionLocal

    job_id = await _add_job(concurrency_user, status="CANCEL_REQUESTED",
                            age_seconds=STALE_JOB_SECONDS + 60)

    async with SessionLocal() as db:
        await assert_user_concurrency(db, str(concurrency_user), "FREE")

    assert await _status_of(job_id) == "CANCELLED"


@pytest.mark.asyncio
async def test_recent_cancel_requested_row_is_left_alone(concurrency_user):
    from suspensionlab.backend.core.compute_governance import assert_user_concurrency
    from suspensionlab.backend.database.core import SessionLocal

    job_id = await _add_job(concurrency_user, status="CANCEL_REQUESTED", age_seconds=5)

    async with SessionLocal() as db:
        await assert_user_concurrency(db, str(concurrency_user), "FREE")

    assert await _status_of(job_id) == "CANCEL_REQUESTED"


def test_stale_window_is_derived_from_real_job_durations():
    """600 s: ~4.8x the longest measured job (a 14-DOF lap at 117-126 s)."""
    from suspensionlab.backend.core.compute_governance import STALE_JOB_SECONDS

    longest_measured_job_s = 126
    assert STALE_JOB_SECONDS >= 3 * longest_measured_job_s
    assert STALE_JOB_SECONDS <= 1800


@pytest.mark.asyncio
async def test_heartbeat_stamps_sql_without_redis(concurrency_user):
    """The SQL heartbeat runs with no Redis, which is the serverless case.

    Without this the RUNNING row a killed process leaves behind never ages, and
    the stale-job check has nothing to measure.
    """
    import asyncio
    from sqlalchemy import select
    from suspensionlab.backend.database.core import SessionLocal
    from suspensionlab.backend.database.models.job import JobRecord
    from suspensionlab.backend.workers.unified_worker import _worker_heartbeat_async

    job_id = await _add_job(concurrency_user, status="RUNNING", age_seconds=60)
    before = datetime.now(timezone.utc)

    task = asyncio.create_task(_worker_heartbeat_async(str(job_id), None))
    await asyncio.sleep(6.0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    async with SessionLocal() as db:
        row = (await db.execute(select(JobRecord).where(JobRecord.id == job_id))).scalars().first()
        assert row.last_heartbeat is not None
        stamp = row.last_heartbeat
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        assert stamp > before
