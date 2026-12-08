"""
tests/test_compute_pool_keeps_loop_free.py
==========================================
A solve must not stop the server answering anyone else.

Every guarded inline solver route called its solver synchronously inside an
async handler, and the deployment runs one uvicorn worker, so a solve owned the
event loop for its whole duration: during a 24 s tornado that worker answered
nobody, including /health. The fix routes the call through `bounded_run` on the
compute pool, which keeps today's concurrency (the pool defaults to one worker)
and frees the loop.

These tests drive the real app and the real route path through its middleware;
only the auth dependency is overridden. The solver is replaced by a fixed sleep
on purpose: what is measured is whether a *cheap, unguarded* request can finish
while a solve is in flight, not how fast the solver is, and not how fast the
machine running the suite is.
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
from suspensionlab.backend.api.routes import vnv_routes
from suspensionlab.backend.api.routes.solver_gate import solver_gate
from suspensionlab.backend.core.compute_governance import bounded_run
from suspensionlab.backend.security.auth import verify_api_key

SOLVE_SECONDS = 2.0
#: A solve that owns the event loop lets no cheap request finish while it runs, so
#: the property is counted rather than timed. A wall-clock bound measures the
#: runner: on a loaded CI box one /health can take half a second for reasons that
#: have nothing to do with the compute pool, and a literal threshold then fails on
#: a tree that is correct.
MIN_CHEAP_DURING_SOLVE = 3

FAKE_USER = SimpleNamespace(
    user_id=uuid.uuid4(),
    plan="ENTERPRISE",
    is_trial=False,
    is_admin=True,
    team_id=None,
    email="pool-test@example.com",
)


async def _fake_gate():
    """Stand in for the guard: this test is about the loop, not the lease."""
    yield FAKE_USER


@pytest.fixture
def app_client():
    async def _db():
        yield None

    from suspensionlab.backend.database.core import get_db_dependency

    app.dependency_overrides[verify_api_key] = lambda: FAKE_USER
    app.dependency_overrides[solver_gate] = _fake_gate
    app.dependency_overrides[get_db_dependency] = _db
    try:
        yield
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_a_solve_does_not_block_a_cheap_request(app_client, monkeypatch):
    """Cheap requests finish while the solve is in flight: counted, not timed.

    The solve announces that it has started and announces when it is done, and
    the test counts the cheap requests that complete in between. A solve running
    on the event loop lets none of them through, however slow or fast the machine
    happens to be.
    """
    solve_running = threading.Event()
    solve_finished = threading.Event()

    def slow_suite(model_filter=None):
        solve_running.set()
        time.sleep(SOLVE_SECONDS)
        solve_finished.set()
        return []

    monkeypatch.setattr(vnv_routes, "run_vnv_suite", slow_suite)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Warm the cheap path: this measures what a solve imposes, not the cost
        # of the first request through the stack.
        await client.get("/health")

        solve = asyncio.create_task(client.get("/api/v1/vnv/run"))

        started_at = time.monotonic()
        while not solve_running.is_set():
            assert time.monotonic() - started_at < SOLVE_SECONDS + 5, (
                "the solve never announced that it started, so nothing was in flight"
            )
            await asyncio.sleep(0.01)

        completed_in_flight = 0
        while not solve_finished.is_set():
            cheap = await client.get("/health")
            assert cheap.status_code == 200
            # A request that finishes in the same instant the solve ends proves
            # nothing either way, so it is not counted.
            if not solve_finished.is_set():
                completed_in_flight += 1
            await asyncio.sleep(0.01)
        solved = await solve

    assert solved.status_code == 200, solved.text
    print(
        f"{completed_in_flight} cheap requests completed while a "
        f"{SOLVE_SECONDS:.1f}s solve was in flight"
    )
    assert completed_in_flight >= MIN_CHEAP_DURING_SOLVE, (
        f"only {completed_in_flight} cheap requests completed while a "
        f"{SOLVE_SECONDS:.1f}s solve was in flight: the solve is holding the event "
        f"loop, not the compute pool"
    )


@pytest.mark.asyncio
async def test_a_refusal_raised_inside_the_pool_reaches_the_caller():
    """An HTTPException must cross the executor boundary intact.

    The solver refuses with a typed status and a sentence the customer reads.
    Moving the call onto a thread pool must not turn that into a 500.
    """

    def refuses():
        raise HTTPException(status_code=429, detail="Concurrency limit reached: earlier solve still finishing.")

    with pytest.raises(HTTPException) as raised:
        await bounded_run(refuses)

    assert raised.value.status_code == 429
    assert "earlier solve still finishing" in raised.value.detail


@pytest.mark.asyncio
async def test_a_route_refusal_from_the_pool_is_not_flattened_to_500(app_client, monkeypatch):
    def refuses(model_filter=None):
        raise HTTPException(status_code=429, detail="Concurrency limit reached: earlier solve still finishing.")

    monkeypatch.setattr(vnv_routes, "run_vnv_suite", refuses)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/vnv/run")

    assert response.status_code == 429, response.text
    assert "earlier solve still finishing" in response.text
