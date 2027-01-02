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
    """Put the guard on an instance with a known ceiling and a known resident size."""
    monkeypatch.setattr(
        memory_budget, "memory_limit", lambda: (total_mb, memory_budget.LIMIT_FROM_CGROUP)
    )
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


# ── 2b. The ceiling is the container's, not a constant ───────────────────────
#
# The guard used to compare the process's RSS to a hardcoded 512 MB. In CI that
# process is the pytest runner: 3000 tests under --cov, well past 416 MB, so
# "free" clamped to zero and a 0.55 MB sweep was refused with "about 0 MB
# free". The limit now comes from the container's cgroup, and these tests give
# the guard a real limit file to read instead of asserting on this box's numbers.


def _container_limit(tmp_path, monkeypatch, text: str, name: str = "memory.max"):
    """Point the guard at one cgroup limit file containing `text`."""
    path = tmp_path / name
    path.write_text(text, encoding="ascii")
    monkeypatch.setattr(memory_budget, "CGROUP_LIMIT_FILES", (str(path),))
    monkeypatch.delenv("SL_INSTANCE_MEMORY_MB", raising=False)
    return path


def test_guard_admits_a_small_request_when_the_container_is_large(tmp_path, monkeypatch):
    """CI's refusal, as a test: a 600 MB runner is not a 512 MB API instance."""
    _container_limit(tmp_path, monkeypatch, str(8 * 1024 * 1024 * 1024))
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 600.0)

    assert memory_budget.instance_memory_mb() == 8192.0
    # 0.55 MB is the request that was refused with "about 0 MB free".
    memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")


def test_guard_still_refuses_on_a_512_mb_container(tmp_path, monkeypatch):
    """Unchanged where it matters: a real 512 MB instance with no room left."""
    _container_limit(tmp_path, monkeypatch, str(512 * 1024 * 1024))
    monkeypatch.setattr(
        memory_budget, "current_rss_mb", lambda: 512.0 - memory_budget.RESERVE_MB
    )

    with pytest.raises(HTTPException) as exc:
        memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")

    assert exc.value.status_code == 413
    assert "512 MB" in exc.value.detail
    assert "about 0 MB free" in exc.value.detail
    assert "Nothing was run" in exc.value.detail


def test_guard_reads_v1_bytes_and_both_no_limit_spellings(tmp_path, monkeypatch):
    """v1 states bytes and spells no-limit as a huge number; v2 spells it `max`."""
    _container_limit(
        tmp_path, monkeypatch, str(1024 * 1024 * 1024), name="memory.limit_in_bytes"
    )
    assert memory_budget.instance_memory_mb() == 1024.0

    _container_limit(tmp_path, monkeypatch, "max")
    assert memory_budget.instance_memory_mb() == memory_budget.NO_LIMIT

    _container_limit(tmp_path, monkeypatch, "9223372036854771712")
    assert memory_budget.instance_memory_mb() == memory_budget.NO_LIMIT


def test_falls_back_to_512_only_when_no_limit_is_readable(tmp_path, monkeypatch):
    monkeypatch.setattr(
        memory_budget, "CGROUP_LIMIT_FILES", (str(tmp_path / "absent"),)
    )
    monkeypatch.delenv("SL_INSTANCE_MEMORY_MB", raising=False)
    assert memory_budget.instance_memory_mb() == memory_budget.DEFAULT_INSTANCE_MEMORY_MB


def test_explicit_ceiling_wins_over_the_container(tmp_path, monkeypatch):
    _container_limit(tmp_path, monkeypatch, str(512 * 1024 * 1024))
    monkeypatch.setenv("SL_INSTANCE_MEMORY_MB", "2048")
    assert memory_budget.instance_memory_mb() == 2048.0


def _assumed_ceiling(monkeypatch, tmp_path, *, baseline_mb: float, now_mb: float):
    """No readable limit, and a process whose resident size is known."""
    monkeypatch.setattr(memory_budget, "CGROUP_LIMIT_FILES", (str(tmp_path / "absent"),))
    monkeypatch.delenv("SL_INSTANCE_MEMORY_MB", raising=False)
    monkeypatch.setattr(memory_budget, "_baseline_rss_mb", baseline_mb)
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: now_mb)


def test_a_runner_already_holding_600_mb_is_admitted_for_a_small_request(tmp_path, monkeypatch):
    """CI's case: the pytest footprint is the baseline, not a request's growth.

    With no readable limit the guard measures growth since the process first
    asked, not the whole resident size: a runner already holding 600 MB was
    refused a 0.55 MB sweep with "about 0 MB free" when its footprint was
    charged against the assumed 512 MB.
    """
    _assumed_ceiling(monkeypatch, tmp_path, baseline_mb=600.0, now_mb=610.0)

    assert memory_budget.memory_limit() == (512.0, memory_budget.LIMIT_ASSUMED)
    assert memory_budget.available_compute_mb() == 512.0 - memory_budget.RESERVE_MB - 10.0
    memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")
    assert sweep_route._sweep_chunk_columns(625) == SWEEP_CHUNK_COLUMNS


def test_a_process_that_grew_past_its_headroom_is_still_refused(tmp_path, monkeypatch):
    """Growth after the baseline is charged, so a full instance still refuses."""
    _assumed_ceiling(monkeypatch, tmp_path, baseline_mb=100.0, now_mb=520.0)

    assert memory_budget.available_compute_mb() == 0.0
    with pytest.raises(HTTPException) as exc:
        memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")

    assert exc.value.status_code == 413
    assert "assumed" in exc.value.detail
    assert "about 0 MB free" in exc.value.detail


def test_the_incident_request_is_refused_on_an_assumed_ceiling(tmp_path, monkeypatch):
    """The 452 MB sweep that took the API down cannot fit 512 MB, growth or not."""
    _assumed_ceiling(monkeypatch, tmp_path, baseline_mb=100.0, now_mb=150.0)

    assert memory_budget.available_compute_mb() == 512.0 - memory_budget.RESERVE_MB - 50.0
    with pytest.raises(HTTPException) as exc:
        memory_budget.require_compute_mb(452.0, what="the sweep grid", reduce_hint="grid_res")

    assert exc.value.status_code == 413


def test_a_read_limit_is_authoritative_even_when_the_process_is_over_it(tmp_path, monkeypatch):
    """A ceiling that was actually read is never discarded."""
    _container_limit(tmp_path, monkeypatch, str(512 * 1024 * 1024))
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 900.0)

    with pytest.raises(HTTPException) as exc:
        memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")

    assert exc.value.status_code == 413
    assert "read from the container's cgroup limit" in exc.value.detail


def test_the_refusal_says_where_the_ceiling_came_from(tmp_path, monkeypatch):
    """The message is where a deploy can be audited for which limit it used."""
    _container_limit(tmp_path, monkeypatch, str(512 * 1024 * 1024))
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 416.0)
    monkeypatch.setattr(memory_budget, "_baseline_rss_mb", 120.0)

    with pytest.raises(HTTPException) as exc:
        memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")

    assert "512 MB in total" in exc.value.detail
    assert "read from the container's cgroup limit" in exc.value.detail
    assert "416 MB resident" in exc.value.detail
    # The baseline is not part of the arithmetic when the ceiling was read, and printing it
    # beside a resident figure read in the same breath implies a growth comparison the code
    # never made. It belongs in the message only where it is used: an assumed ceiling.
    assert "baseline" not in exc.value.detail


def test_the_refusal_names_the_baseline_only_when_it_is_used(tmp_path, monkeypatch):
    """An assumed ceiling is measured against growth since the baseline, so it is named."""
    monkeypatch.setattr(memory_budget, "CGROUP_LIMIT_FILES", (str(tmp_path / "absent"),))
    monkeypatch.delenv("SL_INSTANCE_MEMORY_MB", raising=False)
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 700.0)
    monkeypatch.setattr(memory_budget, "_baseline_rss_mb", 120.0)

    with pytest.raises(HTTPException) as exc:
        memory_budget.require_compute_mb(0.55, what="the sweep grid", reduce_hint="grid_res")

    assert "120 MB baseline" in exc.value.detail
    assert "assumed" in exc.value.detail


def test_a_ci_ceiling_admits_the_suite_that_grew_past_512(tmp_path, monkeypatch):
    """The CI setting: an explicit ceiling, so the runner's own growth is not a refusal.

    Run 47712837630 refused a 10x10 sweep at 98% of the suite because the assumed
    512 MB ceiling was 416 MB behind the process's growth. The job now names its
    own ceiling, and the sweep runs.
    """
    monkeypatch.setattr(memory_budget, "CGROUP_LIMIT_FILES", (str(tmp_path / "absent"),))
    monkeypatch.setenv("SL_INSTANCE_MEMORY_MB", "8192")
    monkeypatch.setattr(memory_budget, "_baseline_rss_mb", 300.0)
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 1200.0)

    assert memory_budget.memory_limit() == (8192.0, memory_budget.LIMIT_FROM_ENV)
    assert memory_budget.available_compute_mb() == 8192.0 - memory_budget.RESERVE_MB - 1200.0
    assert_sweep_fits(10)
    assert perform_sweep_sync(_payload(10))


def test_no_limit_means_no_refusal_and_the_measured_chunk(tmp_path, monkeypatch):
    """An unconstrained process gets the full measured chunk, not int(inf)."""
    _container_limit(tmp_path, monkeypatch, "max")
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 600.0)

    assert memory_budget.available_compute_mb() == memory_budget.NO_LIMIT
    assert sweep_route._sweep_chunk_columns(625) == SWEEP_CHUNK_COLUMNS
    assert_sweep_fits(20)

    params = []
    for i in range(5):
        p = QuarterCarParams()
        p.k_s = 19000.0 + 2500.0 * i
        params.append(p)
    profile = RoadProfile(profile_type="step", amplitude=0.05)
    assert _sweep_metrics_in_chunks(params, profile) == _sweep_metrics_vectorized(params, profile)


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


async def _set_stamps(job_id, **values) -> None:
    """Write the job's stamps directly, including NULL.

    The ORM treats None on a column with a server default as "use the default",
    so the NULLs the migrated schema produces can only be reproduced with SQL.
    """
    from sqlalchemy import update
    from suspensionlab.backend.database.core import SessionLocal
    from suspensionlab.backend.database.models.job import JobRecord

    async with SessionLocal() as db:
        await db.execute(update(JobRecord).where(JobRecord.id == job_id).values(**values))
        await db.commit()


@pytest.mark.asyncio
async def test_running_job_with_no_timestamps_still_holds_its_slot(concurrency_user):
    """CI's 202: a RUNNING row with NULL in both stamps counted as zero.

    `started_at` and `last_heartbeat` are nullable with no server default in the
    Alembic schema, so `coalesce(...) >= cutoff` was NULL and the row vanished
    from the count: four seeded RUNNING jobs read as zero and the 429 became a
    202. A row with no evidence of being stale must count.
    """
    from suspensionlab.backend.core.compute_governance import assert_user_concurrency
    from suspensionlab.backend.database.core import SessionLocal

    job_id = await _add_job(concurrency_user, status="RUNNING", age_seconds=5)
    await _set_stamps(job_id, started_at=None, last_heartbeat=None)

    async with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc:
            await assert_user_concurrency(db, str(concurrency_user), "FREE")

    assert exc.value.status_code == 429
    assert "1 running" in exc.value.detail
    assert await _status_of(job_id) == "RUNNING"


@pytest.mark.asyncio
async def test_a_job_that_never_heartbeated_still_ages_out(concurrency_user):
    """Unknown stamps count; a start stamp that is genuinely old still frees the slot."""
    from suspensionlab.backend.core.compute_governance import (
        STALE_JOB_SECONDS,
        assert_user_concurrency,
    )
    from suspensionlab.backend.database.core import SessionLocal

    job_id = await _add_job(
        concurrency_user, status="RUNNING", age_seconds=STALE_JOB_SECONDS + 60
    )
    await _set_stamps(job_id, last_heartbeat=None)

    async with SessionLocal() as db:
        await assert_user_concurrency(db, str(concurrency_user), "FREE")

    assert await _status_of(job_id) == "TIMEOUT"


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
