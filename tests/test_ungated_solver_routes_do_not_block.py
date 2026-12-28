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

Two of these handlers (`/experiments/compare` and `/experiments/batch-optimize`)
still wrap their whole body in `except Exception` and turn an HTTPException from
the service into a 500. That swallow is pre-existing, it behaves identically
before and after the wrap, and it is #393's class of defect rather than this
one's, so it is named here and not changed. The routes that do re-raise a
refusal are covered: `test_a_refusal_through_a_wrapped_route_keeps_its_status`
proves one crosses the pool with its own status and its own sentence.
"""
from __future__ import annotations

import asyncio
import threading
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
    """The cockpit solve runs on the compute pool, so a cheap request is answered while it runs.

    This test used to assert a wall-clock threshold: a cheap request must wait under 0.5 s while
    a 2.0 s cockpit solve was in flight. That measured the runner's load as much as the
    architecture - it came back red at 0.746 s on a loaded CI box, on a branch that touched no
    runtime path. The claim behind it is structural, and it is asserted here without a duration:

      * the solve reports that it is running on a compute-pool thread, which is the property
        ``bounded_run`` exists to provide; and
      * a cheap request is answered while the solve is still in flight - its completion flag is
        still unset when the cheap response arrives - which cannot happen if the solve is
        holding the event loop.

    Either assertion fails if the solve is put back inline on the event loop. The pull request
    records that mutation and the run that failed with it.
    """
    from suspensionlab.backend.core.compute_governance import _on_pool_thread

    started = threading.Event()
    finished = threading.Event()
    seen: dict[str, object] = {}

    def slow_cockpit(**kwargs):
        seen["on_pool_thread"] = _on_pool_thread()
        seen["thread"] = threading.current_thread().name
        started.set()
        try:
            time.sleep(SOLVE_SECONDS)
        finally:
            finished.set()
        return {"channels": []}

    monkeypatch.setattr(
        TelemetryCorrelationService, "get_correlation_cockpit", staticmethod(slow_cockpit)
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/health")

        solve = asyncio.create_task(client.get("/api/v1/telemetry/correlation-cockpit"))

        # Wait for the solve to be in flight, on another thread, so the loop stays free.
        await asyncio.get_running_loop().run_in_executor(None, started.wait, SOLVE_SECONDS * 2)
        assert started.is_set(), "the cockpit solve never started"

        cheap = await client.get("/health")
        cheap_answered_while_solving = not finished.is_set()

        solved = await solve

    assert cheap.status_code == 200
    assert solved.status_code == 200, solved.text
    assert seen["on_pool_thread"] is True, (
        f"the cockpit solve ran on thread {seen['thread']!r}, which is not a compute-pool thread: "
        f"the solve is holding the event loop, not the compute pool"
    )
    assert cheap_answered_while_solving, (
        "the cheap request was only answered once the cockpit solve had finished: the solve is "
        "running on the event loop, not on the compute pool"
    )


@pytest.mark.asyncio
async def test_a_refusal_raised_inside_the_pool_keeps_its_status():
    def refuses():
        raise HTTPException(status_code=402, detail="Monthly simulation quota reached.")

    with pytest.raises(HTTPException) as raised:
        await bounded_run(refuses)

    assert raised.value.status_code == 402
    assert "Monthly simulation quota reached." in raised.value.detail


@pytest.mark.asyncio
async def test_the_trial_simulate_route_does_not_block_a_cheap_request(monkeypatch):
    """POST /trials/simulate solves on the compute pool, so the loop serves work while it runs.

    Called directly rather than over HTTP: the route's database session and rate limiter are not
    what this test measures, and neither is needed to see whether the solve holds the loop.

    This used to time the event loop with a ticker task and assert the worst gap stayed under
    a 0.5 s ceiling, which measured the runner's load as much as the architecture. It now
    asserts the same structural claim as its sibling above, without a duration:

      * the solve reports that it is running on a compute-pool thread; and
      * the event loop takes a turn while the solve is still in flight - the served event is set
        and the solve's completion flag is still unset when it does.

    Either fails if `run_trial_simulation` is put back to solving inline.
    """
    from suspensionlab.backend.api.routes import trial_routes
    from suspensionlab.backend.core.compute_governance import _on_pool_thread

    async def access_granted(*args, **kwargs):
        return SimpleNamespace(id=uuid.uuid4())

    async def usage_recorded(*args, **kwargs):
        return SimpleNamespace(id=uuid.uuid4(), simulation_run_count=1, simulation_run_limit=50)

    monkeypatch.setattr(trial_routes.TrialService, "assert_trial_access", staticmethod(access_granted))
    monkeypatch.setattr(trial_routes.TrialService, "record_trial_usage", staticmethod(usage_recorded))

    started = threading.Event()
    finished = threading.Event()
    seen: dict[str, object] = {}

    def slow_solve(params, road_profile=None):
        seen["on_pool_thread"] = _on_pool_thread()
        seen["thread"] = threading.current_thread().name
        started.set()
        try:
            time.sleep(SOLVE_SECONDS)
        finally:
            finished.set()
        return {"peak_transmissibility": 1.0}

    monkeypatch.setattr(trial_routes, "evaluate_simulation_kpis", slow_solve)

    request = trial_routes.TrialSimulateRequest(params=None, road_profile={"profile_type": "step"})

    solve = asyncio.create_task(
        trial_routes.run_trial_simulation(request, user=FAKE_USER, db=None)
    )

    # A liveness bound, not a speed assertion: how long the pool takes to pick the job up is not
    # what this test measures, so the wait is generous on purpose.
    await asyncio.get_running_loop().run_in_executor(None, started.wait, 30.0)
    assert started.is_set(), "the trial solve never started"

    # One turn of the loop, taken while the solve is in flight. It can only be served if the solve
    # is not holding the loop.
    served = asyncio.Event()
    asyncio.get_running_loop().call_soon(served.set)
    await asyncio.wait_for(served.wait(), timeout=30.0)
    served_while_solving = not finished.is_set()

    result = await solve

    assert result["status"] == "COMPLETED", result
    assert seen["on_pool_thread"] is True, (
        f"the trial solve ran on thread {seen['thread']!r}, which is not a compute-pool thread: "
        f"run_trial_simulation is solving on the event loop"
    )
    assert served_while_solving, (
        "the event loop could not take a turn until the trial solve had finished: "
        "run_trial_simulation is solving inline"
    )


@pytest.mark.asyncio
async def test_a_refusal_through_a_wrapped_route_keeps_its_status(app_client, monkeypatch):
    """A refusal raised inside the pool callable must arrive as its own status and sentence.

    #396 had to prove this for the guarded routes; an HTTPException crossing an executor future is
    exactly where a refusal turns into a 500. /telemetry/channel-detail re-raises HTTPException, and
    the wrapped service call is the only thing between the refusal and the response.
    """
    detail = "channel 'wheel_travel_fl' is not in session 'abc'"

    def refuses(**kwargs):
        raise HTTPException(status_code=404, detail=detail)

    monkeypatch.setattr(TelemetryCorrelationService, "get_channel_detail", staticmethod(refuses))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/v1/telemetry/channel-detail", params={"channel_key": "wheel_travel_fl"}
        )

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == detail
