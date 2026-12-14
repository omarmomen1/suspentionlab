"""What the solver gate actually does, without a database.

The gate is an async-generator dependency, so these tests drive it directly:
entry must refuse an expired or exhausted trial, the unit is reserved before the
handler runs (that reservation is the admission decision, so two solves cannot both
take the last run), and a handler that raises hands the reservation back.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import solver_gate as gate_module


class _FakeTrialService:
    def __init__(self, assert_exc: Exception | None = None, reserve_exc: Exception | None = None) -> None:
        self.assert_calls: list[dict] = []
        self.record_calls: list[dict] = []
        self.release_calls: list[dict] = []
        self._assert_exc = assert_exc
        self._reserve_exc = reserve_exc

    async def assert_trial_access(self, db, user, action="simulate", delta=1):
        self.assert_calls.append({"action": action, "delta": delta})
        if self._assert_exc is not None:
            raise self._assert_exc
        return None

    async def record_trial_usage_atomic(self, db, user, action="simulate", delta=1):
        if self._reserve_exc is not None:
            raise self._reserve_exc
        self.record_calls.append({"action": action, "delta": delta})
        return object()

    async def release_trial_usage_atomic(self, db, user, action="simulate", delta=1):
        self.release_calls.append({"action": action, "delta": delta})
        return object()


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
    assert fake.record_calls == [{"action": "simulate", "delta": 1}], (
        "the unit is reserved on entry, before the handler runs"
    )

    with pytest.raises(StopAsyncIteration):
        await agen.__anext__()

    assert fake.assert_calls == [{"action": "simulate", "delta": 1}]
    assert fake.record_calls == [{"action": "simulate", "delta": 1}], "one unit, not two"
    assert fake.release_calls == [], "a completed solve keeps its unit"


@pytest.mark.asyncio
async def test_a_solve_that_raises_is_not_charged(monkeypatch, user, db):
    fake = _FakeTrialService()
    monkeypatch.setattr(gate_module, "TrialService", fake)

    agen = gate_module.solver_gate(user=user, db=db)
    await agen.__anext__()

    with pytest.raises(RuntimeError):
        await agen.athrow(RuntimeError("solver diverged"))

    assert fake.assert_calls == [{"action": "simulate", "delta": 1}]
    assert fake.record_calls == [{"action": "simulate", "delta": 1}], "the unit was reserved"
    assert fake.release_calls == [{"action": "simulate", "delta": 1}], (
        "a run that never produced a result hands its unit back"
    )


@pytest.mark.asyncio
async def test_a_failed_refund_does_not_replace_the_solver_error(monkeypatch, user, db):
    """Metering must never mask the real failure.

    The refund runs in the gate's finally block, on the way out of a handler that already
    raised. If the refund itself fails, the caller must still see the solver's error, not a
    metering error about a unit nobody asked them about.
    """
    class _ReleaseFails(_FakeTrialService):
        async def release_trial_usage_atomic(self, db, user, action="simulate", delta=1):
            raise RuntimeError("database went away")

    fake = _ReleaseFails()
    monkeypatch.setattr(gate_module, "TrialService", fake)

    agen = gate_module.solver_gate(user=user, db=db)
    await agen.__anext__()
    with pytest.raises(RuntimeError) as raised:
        await agen.athrow(RuntimeError("solver diverged"))
    assert "solver diverged" in str(raised.value)
    assert len(fake.release_calls) == 0
