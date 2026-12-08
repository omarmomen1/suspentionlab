"""
tests/test_trial_register_does_not_solve.py
===========================================
POST /api/v1/trials/register takes no session, and it used to make the server run
two quarter-car solves: the seeded baseline and the +10% front-arb hero candidate.
On a 0.1 CPU instance that is a compute amplification vector with a public door.

Every trial is seeded from the same fixed evaluation dataset, so those two
computations are deterministic for a given physics version and dataset. They are
now memoised and warmed at startup: no solve on the request path once the app has
started, and a cold process computes the two fixed seeds once.

These tests assert exactly that and nothing wider. The solver calls are counted by
instrumenting `evaluate_simulation_kpis`, not inferred from timing.
"""
from __future__ import annotations

import uuid

import pytest

from suspensionlab.backend.services import trial_service


def _register_body() -> dict:
    return {
        "email": f"nosolve-{uuid.uuid4().hex[:10]}@apex-eval.com",
        "password": "PublicDoor123!45",
        "name": "No Solve Probe",
        "organization_name": "No Solve Motors",
    }


@pytest.fixture
def counted_solver(monkeypatch):
    """Count every solver call, and still return the real numbers."""
    calls: list = []
    real = trial_service.evaluate_simulation_kpis

    def counting(params, *args, **kwargs):
        calls.append(dict(params))
        return real(params, *args, **kwargs)

    monkeypatch.setattr(trial_service, "evaluate_simulation_kpis", counting)
    return calls


@pytest.mark.asyncio
async def test_an_unauthenticated_register_with_a_warm_memo_calls_no_solver(
    client, counted_solver
):
    base, cand = trial_service.seeded_evaluation_params()
    trial_service.seeded_evaluation_kpis(base, cand)  # warm the memo
    counted_solver.clear()

    response = await client.post("/api/v1/trials/register", json=_register_body())

    assert response.status_code in (200, 201), response.text
    assert counted_solver == [], (
        f"registering made {len(counted_solver)} solver call(s) with a warm memo: "
        "an unauthenticated POST is still making the server compute"
    )


@pytest.mark.asyncio
async def test_a_cold_memo_computes_once_and_the_second_register_does_not(
    client, counted_solver
):
    trial_service._EVALUATION_SEED_MEMO.clear()

    first = await client.post("/api/v1/trials/register", json=_register_body())
    assert first.status_code in (200, 201), first.text
    after_first = len(counted_solver)
    assert after_first == 2, f"a cold memo should compute the two seeds once, made {after_first} call(s)"

    second = await client.post("/api/v1/trials/register", json=_register_body())
    assert second.status_code in (200, 201), second.text
    assert len(counted_solver) == after_first, (
        "the second registration computed again: the memo is not being hit"
    )


@pytest.mark.asyncio
async def test_the_memo_returns_the_numbers_a_direct_computation_returns(counted_solver):
    """A cache that returns plausible numbers is indistinguishable from a bug."""
    trial_service._EVALUATION_SEED_MEMO.clear()
    base, cand = trial_service.seeded_evaluation_params()

    memo_baseline, memo_candidate = trial_service.seeded_evaluation_kpis(base, cand)
    direct_baseline = trial_service.evaluate_simulation_kpis(base)
    direct_candidate = trial_service.evaluate_simulation_kpis(cand)

    assert memo_baseline == direct_baseline
    assert memo_candidate == direct_candidate
    # Note: the two seeds currently produce identical numbers, because the
    # quarter-car model ignores k_arb_f (4500 -> 4950 changes nothing while k_s
    # +20% does). That is a separate truthfulness defect, reported to Main and
    # deliberately not fixed here.
