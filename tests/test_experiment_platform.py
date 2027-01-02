"""
tests/test_experiment_platform.py
=================================
Automated backend verification for the Engineering Experiment + Compare + Optimization platform.
Tests:
- Experiment creation and execution with real physics
- Mandatory tradeoff exposure ("What Got Worse" alongside "What Improved")
- Physical engineering causality chain generation
- Deterministic reproducibility from stored experiment definition
- Deep comparison ("Why is B better than A?")
- Multi-objective Pareto frontier batch optimization
- Input validation & physical boundaries
- Multi-tenant isolation & access control
"""
import uuid
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_experiment_creation_and_execution(authenticated_client: AsyncClient):
    payload = {
        "question": "What happens if I increase front roll stiffness by 10%?",
        "hypothesis": "Increasing front spring rate improves platform stability at the cost of curb harshness.",
        "parent_setup": {
            "m_s": 320.0,
            "m_u": 45.0,
            "k_s": 35000.0,
            "c": 2200.0,
            "k_t": 220000.0,
            "MR": 0.85,
        },
        "parameter_changes": [
            {"parameter": "k_s", "change_pct": 10.0}
        ],
        "author": "Marcus Vance (Senior Dynamics Engineer)",
    }

    resp = await authenticated_client.post("/api/v1/experiments/run", json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()

    # Core metadata
    assert "id" in data
    assert data["question"] == payload["question"]
    assert data["author"] == payload["author"]
    assert data["validation_state"] == "UNVALIDATED"
    assert data["status"] in ("COMPLETED", "VIOLATED")
    assert "result_hash" in data
    assert len(data["result_hash"]) == 64

    # Parameter diffs
    assert len(data["parameter_changes"]) >= 1
    ks_change = next(c for c in data["parameter_changes"] if c["parameter"] == "k_s")
    assert ks_change["baseline"] == 35000.0
    assert ks_change["candidate"] == 38500.0
    assert ks_change["delta_pct"] == 10.0
    assert ks_change["unit"] == "N/m"

    # Real simulation metrics
    assert "baseline_metrics" in data
    assert "candidate_metrics" in data
    assert data["candidate_metrics"]["ride_freq_hz"] > data["baseline_metrics"]["ride_freq_hz"]

    # Improvements & Mandatory Regressions (Tradeoffs)
    assert isinstance(data["improvements"], list)
    assert isinstance(data["regressions"], list)
    # Tradeoffs must not be empty when spring rate is stiffened
    assert len(data["regressions"]) >= 1
    for reg in data["regressions"]:
        assert "metric" in reg
        assert "delta_pct" in reg
        assert "reason" in reg

    # Engineering causality chain
    assert isinstance(data["causal_chain"], list)
    assert len(data["causal_chain"]) >= 2
    chain_str = " ".join(data["causal_chain"])
    assert "spring stiffness" in chain_str or "frequency" in chain_str

    # Constraints
    assert "constraints_passed" in data
    assert isinstance(data["constraint_details"], list)
    assert len(data["constraint_details"]) >= 2


@pytest.mark.asyncio
async def test_experiment_reproducibility_and_retry(authenticated_client: AsyncClient):
    # 1. Run initial experiment
    payload = {
        "question": "What happens if damping is decreased by 15%?",
        "parent_setup": {
            "m_s": 300.0,
            "m_u": 40.0,
            "k_s": 32000.0,
            "c": 2400.0,
        },
        "parameter_changes": [
            {"parameter": "c", "change_pct": -15.0}
        ],
    }
    resp1 = await authenticated_client.post("/api/v1/experiments/run", json=payload)
    assert resp1.status_code == 201
    exp_data = resp1.json()
    exp_id = exp_data["id"]
    original_hash = exp_data["result_hash"]

    # 2. Get by ID
    get_resp = await authenticated_client.get(f"/api/v1/experiments/{exp_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == exp_id

    # 3. Retry / verify reproducibility
    retry_resp = await authenticated_client.post(f"/api/v1/experiments/{exp_id}/retry")
    assert retry_resp.status_code == 200
    retry_data = retry_resp.json()
    assert retry_data["reproduced"] is True
    assert retry_data["hash_matched"] is True
    assert retry_data["original_hash"] == original_hash
    assert retry_data["verification_status"] == "REPRODUCED_VERIFIED"


@pytest.mark.asyncio
async def test_deep_setup_comparison_why_b_is_better(authenticated_client: AsyncClient):
    payload = {
        "setup_a": {
            "m_s": 320.0,
            "k_s": 35000.0,
            "c": 2200.0,
        },
        "setup_b": {
            "m_s": 320.0,
            "k_s": 42000.0,
            "c": 2600.0,
        },
    }

    resp = await authenticated_client.post("/api/v1/experiments/compare", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    # Must explicitly address all comparison dimensions
    assert "what_changed" in data
    assert "what_improved" in data
    assert "what_got_worse" in data  # MANDATORY
    assert "engineering_causality" in data
    assert "evidence" in data
    assert "verdict" in data
    assert "confidence" in data

    # Parameter diffs in engineering units
    assert len(data["what_changed"]) >= 2
    for change in data["what_changed"]:
        assert "parameter" in change
        assert "unit" in change
        assert "delta_pct" in change

    # Regressions must expose tradeoffs
    assert len(data["what_got_worse"]) >= 1


#: Sweeps the route handed to a worker during a test: (job_id, payload) per submission.
_SUBMITTED_SWEEPS: list = []


@pytest.fixture
def submitted_sweeps(monkeypatch):
    """Capture what the route queues instead of running a real sweep in a unit test.

    The frontier itself is proved against the worker entrypoint in
    tests/test_batch_optimize_is_a_job.py; this fixture only records the handoff.
    """
    from suspensionlab.backend.api.routes import experiment_routes
    from suspensionlab.backend.workers import task_queue

    class _NoQueue:
        def enqueue(self, *args, **kwargs):
            raise RuntimeError("no queue in tests")

    _SUBMITTED_SWEEPS.clear()
    monkeypatch.setattr(task_queue, "job_queue", _NoQueue())
    monkeypatch.setattr(
        experiment_routes,
        "_start_in_process",
        lambda job_id, payload, carrier: _SUBMITTED_SWEEPS.append((job_id, payload)),
    )
    yield _SUBMITTED_SWEEPS
    _SUBMITTED_SWEEPS.clear()


async def _ensure_test_user(db_session):
    """The jobs table has a foreign key to users, so the test user has to exist."""
    from suspensionlab.backend.database.models.user import User

    await db_session.merge(
        User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
            email="test@suspensionlab.pro",
            password_hash="x",
        )
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_multi_objective_pareto_batch_optimization(
    authenticated_client: AsyncClient, db_session, submitted_sweeps
):
    await _ensure_test_user(db_session)
    payload = {
        "base_params": {
            "m_s": 320.0,
            "m_u": 45.0,
            "k_s": 35000.0,
            "c": 2200.0,
        },
        "param_ranges": {
            "k_s": [25000.0, 45000.0, 4],
            "c": [1600.0, 2800.0, 4],
        },
    }

    resp = await authenticated_client.post("/api/v1/experiments/batch-optimize", json=payload)
    # A sweep is a job: the request starts it and answers with the receipt, never with
    # the frontier. The frontier is polled from GET /api/v1/jobs/{job_id}, so a host
    # slower than the sweep shows a job still running instead of an error page.
    assert resp.status_code == 202
    data = resp.json()
    assert data["job_id"]
    assert data["status"] == "PENDING"
    assert data["poll_url"] == f"/api/v1/jobs/{data['job_id']}"

    # The queued job carries exactly the request the caller made; nothing is defaulted
    # or dropped between the route and the worker that runs the sweep.
    queued = submitted_sweeps
    assert len(queued) == 1
    job_id, job_payload = queued[0]
    assert job_id == data["job_id"]
    assert job_payload["base_params"] == payload["base_params"]
    assert job_payload["param_ranges"] == payload["param_ranges"]


@pytest.mark.asyncio
async def test_experiment_physical_domain_errors(authenticated_client: AsyncClient):
    # Invalid negative mass
    bad_payload = {
        "question": "What happens with negative sprung mass?",
        "parent_setup": {
            "m_s": -300.0,
            "k_s": 35000.0,
            "c": 2200.0,
        },
    }
    resp = await authenticated_client.post("/api/v1/experiments/run", json=bad_payload)
    assert resp.status_code == 400
    assert "must be a strictly positive value" in resp.json()["detail"] or "mass" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_experiment_tenant_isolation(client: AsyncClient, mock_user):
    from suspensionlab.backend.security.auth import verify_api_key, UserContext
    from suspensionlab.backend.api.main import app

    # User 1 creates an experiment
    user1 = UserContext(
        user_id="11111111-1111-1111-1111-111111111111",
        plan="pro",
        email="user1@suspensionlab.pro",
        name="User One",
        onboarding_complete=True,
        team_id=None,
    )
    app.dependency_overrides[verify_api_key] = lambda: user1

    payload = {
        "question": "User 1 private hypothesis",
        "parent_setup": {"k_s": 35000.0, "c": 2200.0},
    }
    resp1 = await client.post("/api/v1/experiments/run", json=payload)
    assert resp1.status_code == 201
    exp_id = resp1.json()["id"]

    # User 2 tries to access User 1's experiment
    user2 = UserContext(
        user_id="22222222-2222-2222-2222-222222222222",
        plan="pro",
        email="user2@suspensionlab.pro",
        name="User Two",
        onboarding_complete=True,
        team_id=None,
    )
    app.dependency_overrides[verify_api_key] = lambda: user2

    resp2 = await client.get(f"/api/v1/experiments/{exp_id}")
    assert resp2.status_code == 403
    assert "Access denied" in resp2.json()["detail"]

    app.dependency_overrides.pop(verify_api_key, None)


@pytest.mark.asyncio
async def test_compare_setups_with_provenance_metadata(authenticated_client: AsyncClient):
    """Verify that comparing setups containing _provenance, string names, and metadata succeeds with 200 (no 422)."""
    payload = {
        "setup_a": {
            "name": "Setup A — Baseline",
            "k_s": 35000.0,
            "c": 2200.0,
            "m_s": 320.0,
            "k_t": 220000.0,
            "k_arb_f": 16000.0,
            "_provenance": {
                "clone_from": "faf9aa9c-a759-464b-8ac5-5f4d6d8c83a1",
                "optimization_id": "opt-9812",
                "user": "engineer@team.com",
            },
        },
        "setup_b": {
            "name": "Setup B — Candidate",
            "k_s": 42000.0,
            "c": 2600.0,
            "m_s": 320.0,
            "k_t": 220000.0,
            "k_arb_f": 18500.0,
            "_provenance": {
                "clone_from": "compare_setup_b",
            },
        },
    }

    resp = await authenticated_client.post("/api/v1/experiments/compare", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "verdict" in data
    assert "what_changed" in data
    assert "what_improved" in data
    assert "what_got_worse" in data
    # Confirm numeric parameters were correctly extracted
    params_changed = [c["parameter"] for c in data["what_changed"]]
    assert "k_s" in params_changed
    assert "c" in params_changed

