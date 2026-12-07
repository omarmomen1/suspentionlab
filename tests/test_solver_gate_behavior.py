"""What the solver gate actually does, without a database.

The gate is an async-generator dependency, so these tests drive it directly:
entry must refuse an expired or exhausted trial, and the charge must land only
when the handler finished its work.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import solver_gate as gate_module


class _FakeTrialService:
    def __init__(self, assert_exc: Exception | None = None) -> None:
        self.assert_calls: list[dict] = []
        self.record_calls: list[dict] = []
        self._assert_exc = assert_exc

    async def assert_trial_access(self, db, user, action="simulate", delta=1):
        self.assert_calls.append({"action": action, "delta": delta})
        if self._assert_exc is not None:
            raise self._assert_exc
        return None

    async def record_trial_usage(self, db, user, action="simulate", delta=1):
        self.record_calls.append({"action": action, "delta": delta})
        return None


@pytest.fixture
def user():
    return SimpleNamespace(user_id="user-1", plan="TRIAL", is_trial=True)


@pytest.fixture
def db():
    return object()


@pytest.mark.asyncio
async def test_expired_trial_is_refused_before_any_work(monkeypatch, user, db):
    fake = _FakeTrialService(assert_exc=HTTPException(status_code=403, detail="Trial expired"))
    monkeypatch.setattr(gate_module, "TrialService", fake)

    agen = gate_module.solver_gate(user=user, db=db)
    with pytest.raises(HTTPException) as excinfo:
        await agen.__anext__()

    assert excinfo.value.status_code == 403
    assert fake.assert_calls == [{"action": "simulate", "delta": 1}]
    assert fake.record_calls == []


@pytest.mark.asyncio
async def test_a_completed_solve_is_charged_exactly_once(monkeypatch, user, db):
    fake = _FakeTrialService()
    monkeypatch.setattr(gate_module, "TrialService", fake)

    agen = gate_module.solver_gate(user=user, db=db)
    yielded = await agen.__anext__()
    assert yielded is user
    assert fake.record_calls == [], "the run must not be charged before the handler runs"

    with pytest.raises(StopAsyncIteration):
        await agen.__anext__()

    assert fake.assert_calls == [{"action": "simulate", "delta": 1}]
    assert fake.record_calls == [{"action": "simulate", "delta": 1}]


@pytest.mark.asyncio
async def test_a_solve_that_raises_is_not_charged(monkeypatch, user, db):
    fake = _FakeTrialService()
    monkeypatch.setattr(gate_module, "TrialService", fake)

    agen = gate_module.solver_gate(user=user, db=db)
    await agen.__anext__()

    with pytest.raises(RuntimeError):
        await agen.athrow(RuntimeError("solver diverged"))

    assert fake.assert_calls == [{"action": "simulate", "delta": 1}]
    assert fake.record_calls == [], "a run that never produced a result must not spend a trial run"


@pytest.mark.asyncio
async def test_metering_failure_does_not_break_a_finished_response(monkeypatch, user, db):
    class _RecordingFails(_FakeTrialService):
        async def record_trial_usage(self, db, user, action="simulate", delta=1):
            raise RuntimeError("database went away")

    monkeypatch.setattr(gate_module, "TrialService", _RecordingFails())

    agen = gate_module.solver_gate(user=user, db=db)
    await agen.__anext__()
    with pytest.raises(StopAsyncIteration):
        await agen.__anext__()
