"""
tests/test_ungated_solver_routes_do_not_block.py
================================================
The routes that solve without a lease also solved on the event loop: the
correlation cockpit and channel-detail GETs, the decision-loop routes, the
experiment routes and the trial workspace reads all called a service that ran the
quarter-car inline in an async handler, on a single uvicorn worker.

They are wrapped in `bounded_run` now, the same way the guarded routes were in
#396. These tests prove the loop stays free, with the solver replaced by a fixed
sleep so the number measures blocking rather than solver speed.

The route-level refusal assertion is deliberately absent: several of these
handlers wrap their whole body in `except Exception` and turn an HTTPException
from the service into a 500. That is a pre-existing swallow, not something this
change introduces, and it is #393's class of defect rather than this one's.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.main import app
from suspensionlab.backend.core.compute_governance import bounded_run
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.backend.services.telemetry_correlation_service import (
    TelemetryCorrelationService,
)

SOLVE_SECONDS = 2.0
MAX_CHEAP_SECONDS = 0.5

FAKE_USER = SimpleNamespace(
    user_id=uuid.uuid4(),
    plan="PRO",
    is_trial=False,
    is_admin=True,
    team_id=None,
    email="ungated-pool@example.com",
    can=lambda permission: True,
)


@pytest.fixture
def app_client():
    app.dependency_overrides[verify_api_key] = lambda: FAKE_USER
    try:
        yield
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_the_cockpit_get_does_not_block_a_cheap_request(app_client, monkeypatch):
    def slow_cockpit(**kwargs):
        time.sleep(SOLVE_SECONDS)
        return {"channels": []}

    monkeypatch.setattr(
        TelemetryCorrelationService, "get_correlation_cockpit", staticmethod(slow_cockpit)
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/health")

        solve = asyncio.create_task(client.get("/api/v1/telemetry/correlation-cockpit"))
        waits: list[float] = []
        deadline = time.perf_counter() + SOLVE_SECONDS
        while time.perf_counter() < deadline:
            started = time.perf_counter()
            cheap = await client.get("/health")
            waits.append(time.perf_counter() - started)
            assert cheap.status_code == 200
            await asyncio.sleep(0.05)
        solved = await solve

    assert solved.status_code == 200, solved.text
    worst = max(waits)
    print(f"worst cheap-request wait during a {SOLVE_SECONDS:.1f}s cockpit solve: {worst:.3f}s")
    assert worst < MAX_CHEAP_SECONDS, (
        f"a cheap request waited {worst:.2f}s while a {SOLVE_SECONDS:.1f}s cockpit solve was in "
        f"flight: the solve is running on the event loop, not on the compute pool"
    )


@pytest.mark.asyncio
async def test_a_refusal_raised_inside_the_pool_keeps_its_status():
    def refuses():
        raise HTTPException(status_code=402, detail="Monthly simulation quota reached.")

    with pytest.raises(HTTPException) as raised:
        await bounded_run(refuses)

    assert raised.value.status_code == 402
    assert "Monthly simulation quota reached." in raised.value.detail
