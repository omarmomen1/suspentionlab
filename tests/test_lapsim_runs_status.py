"""Behaviour of the polled 14-DOF run view.

These tests use the row the API would have written and check what the page is
told, with no database: `public_status` is a pure function of the job row. The
cases are the ones that matter to a person watching the page:

- a finished run hands back the solver's payload unchanged;
- a run that failed says what the solver said, not "simulation failed";
- a run whose heartbeat stopped is reported as failed with that reason, instead
  of showing "running" forever after an instance restart.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import uuid

from suspensionlab.backend.services.lapsim_runs import (
    LAP_RUN_JOB_TYPE,
    STALE_HEARTBEAT_S,
    public_status,
)


def job(status: str, *, age_s: float = 0.0, error=None, result=None) -> SimpleNamespace:
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid.uuid4(),
        job_type=LAP_RUN_JOB_TYPE,
        status=status,
        error=error,
        result=result,
        last_heartbeat=now - timedelta(seconds=age_s),
        started_at=now - timedelta(seconds=age_s),
    )


def test_completed_run_hands_back_the_payload_unchanged():
    payload = {"total_time_s": 41.2, "telemetry": {"pitch_deg": [0.0, 0.1]}}
    view = public_status(job("COMPLETED", result=payload))
    assert view["status"] == "completed"
    assert view["payload"] == payload


def test_failed_run_quotes_the_solver():
    view = public_status(
        job("FAILED", error="TireModelError: Fz negative at corner FL", result={"error_kind": "solver_error"})
    )
    assert view["status"] == "failed"
    assert "TireModelError" in view["error"]
    assert view["error_kind"] == "solver_error"


def test_running_run_with_a_live_heartbeat_is_running():
    view = public_status(job("RUNNING", age_s=5))
    assert view["status"] == "running"


def test_running_run_with_a_dead_heartbeat_is_reported_as_failed():
    view = public_status(job("RUNNING", age_s=STALE_HEARTBEAT_S + 30))
    assert view["status"] == "failed"
    assert view["error_kind"] == "instance_stopped"
    # What the customer reads: what happened, that it was not their doing, and
    # what we did about it. Not a report of our own internal telemetry.
    assert "restarted" in view["error"]
    assert "not your inputs" in view["error"]
    assert "not counted against your quota" in view["error"]
    assert "nothing was kept" not in view["error"]
    # It must not pretend the solver failed.
    assert "solver failed" not in view["error"].lower()


def test_queued_run_is_queued():
    assert public_status(job("QUEUED"))["status"] == "queued"


def test_naive_heartbeat_from_sqlite_is_read_as_utc():
    """SQLite returns a naive datetime for a timestamptz column; that must not raise."""
    row = job("RUNNING", age_s=5)
    row.last_heartbeat = row.last_heartbeat.replace(tzinfo=None)
    assert public_status(row)["status"] == "running"

    stale = job("RUNNING", age_s=STALE_HEARTBEAT_S + 30)
    stale.last_heartbeat = stale.last_heartbeat.replace(tzinfo=None)
    view = public_status(stale)
    assert view["status"] == "failed"
    assert view["error_kind"] == "instance_stopped"
