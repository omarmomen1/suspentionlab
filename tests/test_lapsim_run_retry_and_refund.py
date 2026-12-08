"""What happens to a run the infrastructure destroyed mid-solve.

Before this, a run whose process died was reported to the customer as "The API
instance stopped while this run was in progress: no heartbeat for 132 s. The
solver's result was lost with the process and nothing was kept." and that was
the end of it: the run was gone, and the trial execution it had been charged at
submit was never given back.

These tests pin the behaviour that replaces it:

- a stopped run is restarted once, automatically, and the page is told so;
- a run that dies a second time is failed with a plain message, not restarted a
  third time, so a request that kills the process cannot loop;
- the trial execution that run consumed is returned, exactly once;
- a run that failed in the solver is never restarted, because the solver's own
  words are the answer there and a retry would just burn the customer's time.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import uuid

import pytest

from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import hash_password
from suspensionlab.backend.services import lapsim_runs
from suspensionlab.backend.services.lapsim_runs import (
    INSTANCE_STOPPED_MESSAGE,
    LAP_RUN_JOB_TYPE,
    MAX_ATTEMPTS,
    RETRY_NOTE,
    STALE_HEARTBEAT_S,
    public_status,
    read_status,
    stopped_run_decision,
)
from suspensionlab.backend.services.trial_service import TrialService


def row(status: str, *, age_s: float = 0.0, retry_count: int = 0, result=None, error=None):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid.uuid4(),
        job_type=LAP_RUN_JOB_TYPE,
        status=status,
        error=error,
        result=result,
        retry_count=retry_count,
        last_heartbeat=now - timedelta(seconds=age_s),
        started_at=now - timedelta(seconds=age_s),
    )


# ─── The decision, as a pure function of the row ─────────────────────────────


def test_a_live_run_is_left_alone():
    assert stopped_run_decision(row("RUNNING", age_s=5))["action"] == "none"


def test_a_stopped_run_with_an_attempt_left_is_restarted():
    decision = stopped_run_decision(row("RUNNING", age_s=STALE_HEARTBEAT_S + 42))
    assert decision["action"] == "retry"
    assert decision["attempt"] == 2
    assert decision["attempts_allowed"] == MAX_ATTEMPTS
    assert "retried automatically" in decision["note"]
    assert "2 of 2" in decision["note"]


def test_a_stopped_run_that_used_its_attempts_is_failed_not_restarted():
    decision = stopped_run_decision(
        row("RUNNING", age_s=STALE_HEARTBEAT_S + 42, retry_count=MAX_ATTEMPTS - 1)
    )
    assert decision["action"] == "fail"
    assert decision["error"] == INSTANCE_STOPPED_MESSAGE
    assert decision["error_kind"] == "instance_stopped"


def test_a_failed_run_is_never_restarted():
    """The solver's own failure is the answer; retrying it only costs the customer time."""
    decision = stopped_run_decision(
        row("FAILED", result={"error_kind": "solver_error"}, error="TireModelError: Fz negative")
    )
    assert decision["action"] == "none"


def test_a_queued_restart_is_visible_to_the_page():
    view = public_status(row("QUEUED", retry_count=1))
    assert view["status"] == "queued"
    assert view["attempt"] == 2
    assert view["attempts_allowed"] == MAX_ATTEMPTS
    assert view["note"] == RETRY_NOTE.format(attempt=2, total=MAX_ATTEMPTS)


def test_the_old_sentence_is_gone():
    view = public_status(row("RUNNING", age_s=STALE_HEARTBEAT_S + 132))
    assert "nothing was kept" not in view["error"]
    assert "no heartbeat for 132 s" not in view["error"]
    assert "restarted" in view["error"]


# ─── The behaviour, against a row the API would have written ─────────────────


async def _user(db_session, email: str = "run-tester@example.com") -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password("StrongPass123!"),
        name="Run Tester",
        plan="FREE",
        onboarding_complete=True,
    )
    db_session.add(u)
    await db_session.commit()
    await db_session.refresh(u)
    return u


async def _stale_job(db_session, user: User, *, retry_count: int = 0, trial_charge=None) -> JobRecord:
    dead = datetime.now(timezone.utc) - timedelta(seconds=STALE_HEARTBEAT_S + 42)
    profile = {"solver_mode": "DYNAMIC_TRANSIENT_14DOF"}
    if trial_charge is not None:
        profile["trial_charge"] = trial_charge
    job = JobRecord(
        id=uuid.uuid4(),
        user_id=user.id,
        job_type=LAP_RUN_JOB_TYPE,
        status="RUNNING",
        params={"solver_mode": "DYNAMIC_TRANSIENT_14DOF"},
        profile=profile,
        started_at=dead,
        last_heartbeat=dead,
        retry_count=retry_count,
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)
    return job


@pytest.mark.asyncio
async def test_a_stopped_run_is_restarted_once_and_says_so(db_session):
    user = await _user(db_session)
    job = await _stale_job(db_session, user)
    restarts = []

    view = await read_status(
        db_session,
        user.id,
        job.id,
        solver=lambda params: {"total_time_s": 41.0},
        restart=lambda job_id, params, solver: restarts.append((job_id, params)),
    )

    assert len(restarts) == 1, "a stopped run must be restarted exactly once"
    assert restarts[0][0] == job.id
    assert restarts[0][1]["solver_mode"] == "DYNAMIC_TRANSIENT_14DOF"
    assert view["status"] == "queued"
    assert view["attempt"] == 2
    assert "retried automatically" in view["note"]

    await db_session.refresh(job)
    assert job.status == "QUEUED"
    assert job.retry_count == 1
    assert job.retry_reason == "instance_stopped"


@pytest.mark.asyncio
async def test_a_run_that_dies_twice_is_failed_given_back_and_not_restarted_again(
    db_session, monkeypatch
):
    user = await _user(db_session, "run-tester-2@example.com")
    charge = {"user_id": str(user.id), "organization_id": None, "runs": 1}
    job = await _stale_job(db_session, user, retry_count=MAX_ATTEMPTS - 1, trial_charge=charge)
    restarts = []

    trial = SimpleNamespace(simulation_run_count=7)

    async def fake_trial(db, user_id=None, organization_id=None):
        return trial

    monkeypatch.setattr(TrialService, "get_trial_for_user", staticmethod(fake_trial))

    view = await read_status(
        db_session,
        user.id,
        job.id,
        solver=lambda params: {},
        restart=lambda job_id, params, solver: restarts.append(job_id),
    )

    assert restarts == [], "the last attempt must not be restarted again"
    assert view["status"] == "failed"
    assert view["error"] == INSTANCE_STOPPED_MESSAGE
    assert view["error_kind"] == "instance_stopped"
    assert trial.simulation_run_count == 6, "the trial run this job consumed is given back"

    await db_session.refresh(job)
    assert job.status == "FAILED"
    assert job.result["refunded"] is True
    assert job.result["charged"] is False

    # Polling again must not refund the same run twice.
    again = await read_status(db_session, user.id, job.id, solver=lambda p: {}, restart=lambda *a: None)
    assert again["status"] == "failed"
    assert trial.simulation_run_count == 6


@pytest.mark.asyncio
async def test_a_solver_failure_is_not_retried(db_session):
    user = await _user(db_session, "run-tester-3@example.com")
    now = datetime.now(timezone.utc)
    job = JobRecord(
        id=uuid.uuid4(),
        user_id=user.id,
        job_type=LAP_RUN_JOB_TYPE,
        status="FAILED",
        params={"solver_mode": "DYNAMIC_TRANSIENT_14DOF"},
        profile={"solver_mode": "DYNAMIC_TRANSIENT_14DOF"},
        result={"error_kind": "solver_error"},
        error="TireModelError: Fz negative at corner FL",
        started_at=now,
        last_heartbeat=now,
        retry_count=0,
    )
    db_session.add(job)
    await db_session.commit()
    restarts = []

    view = await read_status(
        db_session, user.id, job.id, solver=lambda p: {}, restart=lambda *a: restarts.append(a)
    )

    assert restarts == []
    assert view["status"] == "failed"
    assert "TireModelError" in view["error"]
    assert view["error_kind"] == "solver_error"


@pytest.mark.asyncio
async def test_a_run_with_no_trial_charge_is_not_refunded(db_session, monkeypatch):
    """Paid plans are not metered per run on this route, so nothing is given back."""
    user = await _user(db_session, "run-tester-4@example.com")
    job = await _stale_job(db_session, user, retry_count=MAX_ATTEMPTS - 1)

    trial = SimpleNamespace(simulation_run_count=7)
    called = []

    async def fake_trial(db, user_id=None, organization_id=None):
        called.append(user_id)
        return trial

    monkeypatch.setattr(TrialService, "get_trial_for_user", staticmethod(fake_trial))

    view = await read_status(db_session, user.id, job.id, solver=lambda p: {}, restart=lambda *a: None)

    assert view["status"] == "failed"
    assert called == [], "a job with no recorded charge must not touch a trial counter"
    assert trial.simulation_run_count == 7


# ─── The slot: a dead run must not hold the account's only concurrency place ──


@pytest.mark.asyncio
async def test_a_stale_row_is_not_counted_as_in_flight(db_session):
    user = await _user(db_session, "slot-1@example.com")
    await _stale_job(db_session, user)

    assert await lapsim_runs.active_runs(db_session, user.id) == [], (
        "a row whose heartbeat stopped is not in flight, whatever its status says"
    )


@pytest.mark.asyncio
async def test_a_dead_run_is_settled_before_the_slot_is_counted(db_session, monkeypatch):
    """The customer's next submit must not be refused by a run that is already dead."""
    user = await _user(db_session, "slot-2@example.com")
    stale = await _stale_job(db_session, user, retry_count=MAX_ATTEMPTS - 1)
    monkeypatch.setattr(lapsim_runs, "start", lambda *a, **kw: None)

    job = await lapsim_runs.submit(
        db_session,
        user_id=user.id,
        team_id=None,
        request_data={"solver_mode": "DYNAMIC_TRANSIENT_14DOF"},
        solver=lambda params: {},
        max_concurrent=1,
    )

    assert job is not None, "a dead run must not refuse the next one"
    await db_session.refresh(stale)
    assert stale.status == "FAILED"
    assert stale.result["error_kind"] == "instance_stopped"


# ─── The charge: admitted first, billed second ───────────────────────────────


@pytest.mark.asyncio
async def test_a_refused_run_is_never_charged(monkeypatch):
    """429 means nothing ran, so nothing may be billed."""
    from fastapi import HTTPException

    from suspensionlab.backend.api.routes import lap_sim_routes

    events = []

    async def fake_assert(db, user, action="simulate", delta=1):
        events.append("assert")
        return None

    async def fake_record(db, user, action="simulate", delta=1):
        events.append("record")
        return None

    async def busy_submit(*args, **kwargs):
        events.append("submit")
        raise lapsim_runs.LapRunBusy(1, 1, str(uuid.uuid4()))

    monkeypatch.setattr(TrialService, "assert_trial_access", staticmethod(fake_assert))
    monkeypatch.setattr(TrialService, "record_trial_usage", staticmethod(fake_record))
    monkeypatch.setattr(lapsim_runs, "submit", busy_submit)

    user = SimpleNamespace(
        user_id=str(uuid.uuid4()),
        plan="TRIAL",
        is_trial=True,
        organization_id=None,
        team_id=None,
    )

    with pytest.raises(HTTPException) as caught:
        await lap_sim_routes.run_lap_sim(
            {"solver_mode": "DYNAMIC_TRANSIENT_14DOF"}, user=user, db=None
        )

    assert caught.value.status_code == 429
    assert "record" not in events, "a run the API refused must not be billed"
    assert events == ["assert", "submit"]


@pytest.mark.asyncio
async def test_an_admitted_run_is_charged_once_after_admission(monkeypatch):
    from suspensionlab.backend.api.routes import lap_sim_routes

    events = []

    async def fake_assert(db, user, action="simulate", delta=1):
        events.append("assert")
        return None

    async def fake_record(db, user, action="simulate", delta=1):
        events.append("record")
        return None

    async def ok_submit(*args, **kwargs):
        events.append("submit")
        return SimpleNamespace(id=uuid.uuid4())

    monkeypatch.setattr(TrialService, "assert_trial_access", staticmethod(fake_assert))
    monkeypatch.setattr(TrialService, "record_trial_usage", staticmethod(fake_record))
    monkeypatch.setattr(lapsim_runs, "submit", ok_submit)

    user = SimpleNamespace(
        user_id=str(uuid.uuid4()),
        plan="TRIAL",
        is_trial=True,
        organization_id=None,
        team_id=None,
    )

    response = await lap_sim_routes.run_lap_sim(
        {"solver_mode": "DYNAMIC_TRANSIENT_14DOF"}, user=user, db=None
    )

    assert response.status_code == 202
    assert events == ["assert", "submit", "record"], (
        "the charge is recorded after the run is admitted, and only once"
    )


# ─── The refund returns what the run cost, and cannot run twice ──────────────


@pytest.mark.asyncio
async def test_the_refund_returns_exactly_the_charge_and_only_once(db_session, monkeypatch):
    user = await _user(db_session, "refund-once@example.com")
    charge = {"user_id": str(user.id), "organization_id": None, "runs": 1}
    job = await _stale_job(db_session, user, retry_count=MAX_ATTEMPTS - 1, trial_charge=charge)

    trial = SimpleNamespace(simulation_run_count=3)

    async def fake_trial(db, user_id=None, organization_id=None):
        return trial

    monkeypatch.setattr(TrialService, "get_trial_for_user", staticmethod(fake_trial))

    first = await lapsim_runs._refund_trial_run(db_session, job)
    assert first is True
    assert trial.simulation_run_count == 2, "one run charged, one run returned"

    # The settle path records the refund on the row; a second arrival at the
    # refund (another poll, another worker) must not touch the counter again.
    job.result = {**(job.result or {}), "charged": False, "refunded": True}
    await db_session.commit()

    second = await lapsim_runs._refund_trial_run(db_session, job)
    assert second is False
    assert trial.simulation_run_count == 2, "the same run must never be given back twice"


# ─── Is the restart worth having? It is, by the numbers ─────────────────────


def test_the_worst_case_verdict_still_fits_inside_the_page_deadline():
    """Two attempts, each found dead one stale window after it stopped.

    The page gives up ten minutes after submit (frontend/lib/v2/lap14.ts). The
    worst case a customer can sit through with one automatic restart is two full
    laps plus two stale windows; if that did not fit, the restart would hand the
    customer a longer wait and the same failure, and a plain refund would be the
    kinder answer.
    """
    measured_lap_s = 126.0  # measured on the free API instance, 2026-12-06
    page_deadline_s = 600.0
    worst_case_s = MAX_ATTEMPTS * measured_lap_s + MAX_ATTEMPTS * STALE_HEARTBEAT_S
    assert worst_case_s < page_deadline_s


@pytest.mark.asyncio
async def test_a_synchronous_lap_is_still_charged_once(monkeypatch):
    """The charge moved, it did not disappear: a QSS lap is billed exactly as before.

    The job path can refuse a run (429), so its charge had to move after
    admission. The synchronous path has nothing that refuses it, so it charges
    before the solver runs, and this test exists because moving the charge into
    the job branch alone left the synchronous path unmetered.
    """
    from suspensionlab.backend.api.routes import lap_sim_routes

    events = []

    async def fake_assert(db, user, action="simulate", delta=1):
        events.append("assert")
        return None

    async def fake_record(db, user, action="simulate", delta=1):
        events.append("record")
        return None

    monkeypatch.setattr(TrialService, "assert_trial_access", staticmethod(fake_assert))
    monkeypatch.setattr(TrialService, "record_trial_usage", staticmethod(fake_record))
    monkeypatch.setattr(lap_sim_routes, "_extract_track_segments", lambda data: [])
    monkeypatch.setattr(lap_sim_routes, "_build_vehicle", lambda v: None)
    monkeypatch.setattr(lap_sim_routes, "solve_lap", lambda *a, **k: SimpleNamespace())
    monkeypatch.setattr(lap_sim_routes, "_result_to_dict", lambda result: {"total_time_s": 1.0})

    user = SimpleNamespace(
        user_id=str(uuid.uuid4()),
        plan="TRIAL",
        is_trial=True,
        organization_id=None,
        team_id=None,
    )

    out = await lap_sim_routes.run_lap_sim({"distances": [0.0, 1.0], "curvatures": [0.0, 0.0]}, user=user, db=None)

    # The lap response now carries the aero figure the run used, by design: a payload
    # that grows silently is how a client breaks. The figure is the Formula SAE
    # preset's, which is what this path falls back to when the request supplies no
    # aero of its own, and it says on the response that it is a class-typical
    # assumption rather than a measurement of the car.
    assert out == {
        "total_time_s": 1.0,
        "aero": {
            "cda_m2": 1.44,
            "cla_m2": 3.52,
            "reference_area_m2": 1.6,
            "cd": 0.9,
            "cl": 2.2,
            "provenance": "ASSUMED_DEFAULT",
            "reason": (
                "Class-typical open-wheeler magnitudes: Cd 0.90 and CL 2.20 over 1.60 m2, the "
                "figures physics/lap_sim.py AeroMap already carried. A Formula SAE car's aero "
                "package varies too much between teams for a single published figure to exist."
            ),
            "corroboration": None,
            "source": None,
        },
    }
    assert out["aero"]["provenance"] == "ASSUMED_DEFAULT", (
        "the label has to travel with the number: this figure is an assumption, not a measurement"
    )
    assert out["total_time_s"] == 1.0, "the aero block is additive; the lap time itself is untouched"
    assert events == ["assert", "record"], "a synchronous lap is charged, once"


@pytest.mark.asyncio
async def test_the_whole_double_stop_sequence_returns_only_that_runs_charge(db_session, monkeypatch):
    """The path a live test cannot reach: the restart also dies.

    Run A is charged at submit, found dead, restarted, and found dead again on the
    second attempt. That is the one branch where the customer can be out a run, and
    it needs two process kills on the same run to happen for real, so it is proven
    here against the same rows the API writes: after the second death the row is
    FAILED, and the trial counter reads what it read before the first attempt -
    A's run given back, the earlier runs and B's run left alone.
    """
    user = await _user(db_session, "double-stop@example.com")
    charge_a = {"user_id": str(user.id), "organization_id": None, "runs": 1}
    charge_b = {"user_id": str(user.id), "organization_id": None, "runs": 1}

    # Four runs were used before this lap was submitted.
    trial = SimpleNamespace(simulation_run_count=4)

    async def fake_trial(db, user_id=None, organization_id=None):
        return trial

    monkeypatch.setattr(TrialService, "get_trial_for_user", staticmethod(fake_trial))

    now = datetime.now(timezone.utc)

    # Run A: admitted, then charged by run_lap_sim after submit returned.
    run_a = JobRecord(
        id=uuid.uuid4(),
        user_id=user.id,
        job_type=LAP_RUN_JOB_TYPE,
        status="RUNNING",
        params={"solver_mode": "DYNAMIC_TRANSIENT_14DOF"},
        profile={"solver_mode": "DYNAMIC_TRANSIENT_14DOF", "trial_charge": charge_a},
        started_at=now,
        last_heartbeat=now,
        retry_count=0,
    )
    db_session.add(run_a)
    # Run B: a different run, completed, its charge kept.
    run_b = JobRecord(
        id=uuid.uuid4(),
        user_id=user.id,
        job_type=LAP_RUN_JOB_TYPE,
        status="COMPLETED",
        params={"solver_mode": "DYNAMIC_TRANSIENT_14DOF"},
        profile={"solver_mode": "DYNAMIC_TRANSIENT_14DOF", "trial_charge": charge_b},
        result={"total_time_s": 92.3},
        started_at=now,
        last_heartbeat=now,
        retry_count=0,
    )
    db_session.add(run_b)
    await db_session.commit()

    trial.simulation_run_count += 1  # A's charge at submit
    trial.simulation_run_count += 1  # B's charge at submit
    assert trial.simulation_run_count == 6

    restarts = []

    # First stop: A's process dies. The poll restarts it and charges nothing more.
    dead = now - timedelta(seconds=STALE_HEARTBEAT_S + 42)
    run_a.last_heartbeat = dead
    await db_session.commit()
    first = await read_status(
        db_session, user.id, run_a.id, solver=lambda p: {}, restart=lambda *a: restarts.append(a[0])
    )
    assert first["status"] == "queued", "the first stop is a restart, not a failure"
    assert first["attempt"] == 2
    assert restarts == [run_a.id]
    assert trial.simulation_run_count == 6, "a restart is not a second charge"

    # The restart really starts (as ``start`` would: RUNNING with a fresh
    # heartbeat), and then that process dies too.
    run_a.status = "RUNNING"
    run_a.last_heartbeat = dead
    await db_session.commit()
    second = await read_status(
        db_session, user.id, run_a.id, solver=lambda p: {}, restart=lambda *a: restarts.append(a[0])
    )

    assert restarts == [run_a.id], "the last attempt must not be restarted again"
    assert second["status"] == "failed"
    assert second["error"] == INSTANCE_STOPPED_MESSAGE
    assert second["error_kind"] == "instance_stopped"

    # Exactly one run came back: A's. The four earlier runs and B's run remain.
    assert trial.simulation_run_count == 5, (
        "the failed run's charge is returned and nothing else is credited back"
    )
    assert trial.simulation_run_count != 0, "this is a refund of one run, not a blanket credit"

    await db_session.refresh(run_a)
    assert run_a.status == "FAILED"
    assert run_a.result["error_kind"] == "instance_stopped"
    assert run_a.result["attempts"] == MAX_ATTEMPTS
    assert run_a.result["charged"] is False
    assert run_a.result["refunded"] is True

    # Another poll, another worker: the same run is never given back twice.
    again = await read_status(
        db_session, user.id, run_a.id, solver=lambda p: {}, restart=lambda *a: restarts.append(a[0])
    )
    assert again["status"] == "failed"
    assert trial.simulation_run_count == 5
