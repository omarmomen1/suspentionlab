"""A cancellation that was never delivered is not reported as delivered.

``POST /jobs/{id}/cancel`` wrapped the only mechanism that actually stops a running worker
(the RQ cancel) in a bare ``except: pass``, then answered
"Cancellation requested; worker notified." regardless. The DB row moved to CANCEL_REQUESTED
and the caller was told the worker had been told, when nothing had been told anything. The
job then kept running until its heartbeat expired.

The endpoint now reports what happened: whether the worker was notified, and if not, the
error and the fact that the job waits for the heartbeat sweep.
"""

import asyncio
import uuid

import pytest
import rq.job

import suspensionlab.backend.api.routes.jobs as J


class _Job:
    def __init__(self, status="RUNNING"):
        self.id = uuid.uuid4()
        self.status = status
        self.deleted_at = None


class _Result:
    def __init__(self, job):
        self._job = job

    def scalars(self):
        return self

    def first(self):
        return self._job


class _Db:
    def __init__(self, job):
        self._job = job
        self.updates = []

    async def execute(self, stmt):
        if getattr(stmt, "is_update", False):
            self.updates.append(stmt)
            return None
        return _Result(self._job)

    async def commit(self):
        return None


class _User:
    user_id = str(uuid.uuid4())
    team_id = None
    team_role = None


def _patch_env(monkeypatch, fetch):
    monkeypatch.setattr(rq.job.Job, "fetch", staticmethod(fetch))
    monkeypatch.setattr(J, "job_queue", type("_Q", (), {"connection": None})())
    monkeypatch.setattr(J, "get_async_redis_conn", lambda: None)


def test_failed_notification_is_not_reported_as_delivered(monkeypatch):
    def unreachable(*args, **kwargs):
        raise ConnectionError("redis unavailable")

    _patch_env(monkeypatch, unreachable)
    job = _Job("RUNNING")

    resp = asyncio.run(J.cancel_job(str(job.id), user=_User(), db=_Db(job)))

    # Before the fix the message was "Cancellation requested; worker notified."
    assert "worker notified" not in resp["message"]
    assert "worker could not be notified" in resp["message"]
    assert resp["worker_notified"] is False
    assert "ConnectionError" in resp["notify_error"]
    # The request is still recorded, and the message says what that means.
    assert resp["status"] == "CANCEL_REQUESTED"


def test_delivered_notification_says_so(monkeypatch):
    calls = {}

    class _RqJob:
        def cancel(self):
            calls["cancelled"] = True

    def reachable(job_id, connection=None):
        calls["fetched"] = job_id
        return _RqJob()

    _patch_env(monkeypatch, reachable)
    job = _Job("RUNNING")

    resp = asyncio.run(J.cancel_job(str(job.id), user=_User(), db=_Db(job)))

    assert resp["worker_notified"] is True
    assert resp["notify_error"] is None
    assert calls.get("cancelled") is True
    assert "the worker was notified" in resp["message"]


def test_queued_job_is_cancelled_without_needing_a_worker(monkeypatch):
    def unreachable(*args, **kwargs):
        raise ConnectionError("redis unavailable")

    _patch_env(monkeypatch, unreachable)
    job = _Job("QUEUED")

    resp = asyncio.run(J.cancel_job(str(job.id), user=_User(), db=_Db(job)))

    assert resp["status"] == "CANCELLED"
    assert resp["message"] == "Job cancelled immediately."
