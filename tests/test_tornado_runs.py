"""The tornado's run id is the customer's key, and the run is billed when it is delivered.

Two properties, and both exist because of the same production failure: a 24-second
sensitivity sweep answered the client with a 502 while the API went on to finish the
solve 4.7 s later. The client got an error, the answer was thrown away, and the trial
run had already been spent.

* A retry that presents the run id it was given joins the run that already exists. It
  does not open a second one, does not start a second solve, and does not spend a second
  trial run. This is the half that stops us billing people for our own dropped
  connection.
* The trial run is recorded by the poll that hands the answer over, once, and never by
  the request that merely started the work. A solve the infrastructure dropped costs
  nothing; a solve that completed costs exactly one run however many times the client
  retries or polls.

The service is driven directly against a real database session, the same way
test_trial_charge_per_action.py drives the handling routes, and only ``start`` (which
would launch a background solve) and the trial counter write are stood in for.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.trial_run import TrialRun
from suspensionlab.backend.services import tornado_runs
from suspensionlab.backend.services.trial_service import TrialService

PARAMS = {"params": {"m_s": 1200.0}, "profile": {"profile_type": "step"}}


async def _make_user(db, *, trial: bool = True) -> SimpleNamespace:
    """A real row: jobs.user_id is a foreign key, and the tests run with it enforced."""
    from suspensionlab.backend.database.models.user import User

    uid = uuid.uuid4()
    db.add(
        User(
            id=uid,
            email=f"{uid}@example.test",
            password_hash="not-a-real-hash",
            plan="TRIAL" if trial else "PRO",
        )
    )
    await db.commit()
    return SimpleNamespace(
        user_id=str(uid), plan="TRIAL" if trial else "PRO", team_id=None, is_trial=trial
    )


def _solver(request_data):
    return {"base_kpis": {}, "sensitivities": []}


@pytest.fixture(autouse=True)
def started(monkeypatch):
    """Record the solves the submit would start, without running one."""
    launched: list[str] = []

    def fake_start(job_id, request_data, solver):
        launched.append(str(job_id))

    monkeypatch.setattr(tornado_runs, "start", fake_start, raising=True)
    return launched


@pytest.fixture
def charges(monkeypatch):
    """Record the trial executions actually recorded, through the real charge switch.

    A list of the actions, not a count: the assertions below then say what was
    recorded (nothing, or one ``simulate``), which is the fact that matters, and
    they say it without a bare number standing in for an expectation.
    """
    recorded: list[str] = []

    async def fake_record(db, user, action="simulate", delta=1):
        recorded.append(action)

    monkeypatch.setattr(TrialService, "record_trial_usage", fake_record, raising=True)
    return recorded


async def _rows(db, user) -> list[JobRecord]:
    result = await db.execute(
        select(JobRecord).where(JobRecord.user_id == uuid.UUID(str(user.user_id)))
    )
    return list(result.scalars().all())


async def _finish(db, job, payload=None) -> None:
    job.status = "COMPLETED"
    job.result = payload or {"base_kpis": {"rms_susp_travel": 1.0}, "sensitivities": []}
    job.last_heartbeat = datetime.now(timezone.utc)
    db.add(job)
    await db.commit()


# --------------------------------------------------------------- the run id is the key


async def test_the_submit_opens_one_run_and_names_it(db_session, started):
    user = await _make_user(db_session)

    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    assert started == [str(job.id)], "the solve is started once, in the background"
    assert job.status == "QUEUED"
    assert job.job_type == tornado_runs.TORNADO_JOB_TYPE
    assert len(await _rows(db_session, user)) == 1


async def test_a_retry_with_the_same_id_joins_the_run_it_already_opened(db_session, started):
    """The whole point: the retry after a dropped connection is the same run."""
    user = await _make_user(db_session)
    first = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    again = await tornado_runs.submit(
        db_session, user=user, request_data=PARAMS, solver=_solver, run_id=first.id
    )

    assert again.id == first.id
    assert len(await _rows(db_session, user)) == 1, "one run, not two"
    assert int(again.retry_count or 0) == 0, "joining a live run is not a retry of it"


async def test_a_retry_on_a_finished_run_starts_nothing(db_session, started):
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    await _finish(db_session, job)
    started.clear()

    again = await tornado_runs.submit(
        db_session, user=user, request_data=PARAMS, solver=_solver, run_id=job.id
    )

    assert again.status == "COMPLETED"
    assert started == [], "a finished run is not solved again"
    assert len(await _rows(db_session, user)) == 1


async def test_the_stored_inputs_win_over_the_ones_in_a_retry(db_session, started):
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    await _finish(db_session, job)
    started.clear()

    other = {"params": {"m_s": 1500.0}, "profile": {"profile_type": "step"}}
    again = await tornado_runs.submit(
        db_session, user=user, request_data=other, solver=_solver, run_id=job.id
    )

    assert again.params == PARAMS, "the run answers the inputs it was opened for"


async def test_a_run_id_another_account_opened_is_refused(db_session, started):
    owner = await _make_user(db_session)
    stranger = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=owner, request_data=PARAMS, solver=_solver)

    with pytest.raises(tornado_runs.RunIdNotMine):
        await tornado_runs.submit(
            db_session, user=stranger, request_data=PARAMS, solver=_solver, run_id=job.id
        )


async def test_a_second_sweep_is_refused_while_one_is_in_flight(db_session, started):
    user = await _make_user(db_session)
    running = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    with pytest.raises(tornado_runs.TornadoRunBusy) as busy:
        await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    assert busy.value.active_run_id == str(running.id), "the refusal names the run to poll"
    assert len(await _rows(db_session, user)) == 1


async def test_a_dead_run_does_not_hold_the_slot_forever(db_session, started):
    """A run whose process stopped is not in flight, so the account can submit again."""
    user = await _make_user(db_session)
    dead = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    dead.status = "RUNNING"
    dead.last_heartbeat = datetime.now(timezone.utc) - timedelta(seconds=600)
    db_session.add(dead)
    await db_session.commit()

    fresh = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    assert fresh.id != dead.id


# ------------------------------------------------------------------ billed on delivery


async def test_the_poll_that_hands_the_answer_over_charges_exactly_one_run(
    db_session, started, charges
):
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    await _finish(db_session, job)

    assert charges == [], "starting a solve bills nothing"

    for _ in range(3):
        view = await tornado_runs.read_status(db_session, user=user, run_id=job.id)
        assert view["status"] == "completed"
        assert view["payload"]["sensitivities"] == []

    assert charges == ["simulate"], "three polls, one answer, one run"


async def test_a_poll_that_finds_no_answer_yet_charges_nothing(db_session, started, charges):
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    view = await tornado_runs.read_status(db_session, user=user, run_id=job.id)

    assert view["status"] == "queued"
    assert charges == []


async def test_a_solve_that_failed_charges_nothing(db_session, started, charges):
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    job.status = "FAILED"
    job.error = "MathConvergenceError: solver diverged"
    job.result = {"error_kind": "solver_error", "charged": False}
    db_session.add(job)
    await db_session.commit()

    view = await tornado_runs.read_status(db_session, user=user, run_id=job.id)

    assert view["status"] == "failed"
    assert "solver diverged" in view["error"], "the solver's own words, not a generic line"
    assert charges == []


async def test_a_run_whose_process_stopped_is_failed_and_charged_nothing(
    db_session, started, charges
):
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    job.status = "RUNNING"
    job.last_heartbeat = datetime.now(timezone.utc) - timedelta(seconds=600)
    db_session.add(job)
    await db_session.commit()

    view = await tornado_runs.read_status(db_session, user=user, run_id=job.id)

    assert view["status"] == "failed", "never 'running' forever"
    assert view["error_kind"] == "instance_stopped"
    assert "not counted against your quota" in view["error"]
    assert charges == []
    refreshed = await db_session.get(JobRecord, job.id)
    assert refreshed.status == "FAILED"


async def test_a_paid_account_is_not_charged_per_answer(db_session, started, charges):
    user = await _make_user(db_session, trial=False)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)
    await _finish(db_session, job)

    await tornado_runs.read_status(db_session, user=user, run_id=job.id)

    assert charges == [], "a paid plan is metered at admission, not per answer"
    units = await db_session.execute(select(TrialRun).where(TrialRun.id == job.id))
    assert units.scalar_one_or_none() is None


async def test_the_run_opens_its_trial_unit_at_submit_and_charges_it_once(
    db_session, started, charges
):
    """The unit exists before the answer does, and its charged_at is the switch."""
    user = await _make_user(db_session)
    job = await tornado_runs.submit(db_session, user=user, request_data=PARAMS, solver=_solver)

    unit = await db_session.get(TrialRun, job.id)
    assert unit is not None, "the unit is keyed on the run id the client keeps"
    assert unit.charged_at is None

    await _finish(db_session, job)
    await tornado_runs.read_status(db_session, user=user, run_id=job.id)
    await db_session.refresh(unit)
    assert unit.charged_at is not None
