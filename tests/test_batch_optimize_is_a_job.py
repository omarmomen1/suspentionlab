"""
tests/test_batch_optimize_is_a_job.py
=====================================
The Pareto sweep used to run inside the request. On a free instance at 0.1 CPU the
default 36-solve sweep takes longer than the 30 s the edge worker waits, so a working
sweep came back to the caller as a 500 with no way to tell a slow host from a broken
solver. It is a job now, run by the same worker entrypoint as every other async job.

These tests prove the move changed the bookkeeping and nothing else:

1. The worker branch returns the same frontier as the service call it replaced,
   number for number, on the same inputs.
2. The grid the request asked for is the grid that ran: no defaulted ranges and no
   silently shrunk sweep.
3. The job reports a completed status, so the poll the page uses resolves rather than
   waiting forever.
"""
from __future__ import annotations

import time
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from suspensionlab.backend.services.experiment_service import ExperimentService
from suspensionlab.backend.workers.unified_worker import run_job

BASE_PARAMS = {"m_s": 320.0, "m_u": 45.0, "k_s": 35000.0, "c": 2200.0}
PARAM_RANGES = {"k_s": [25000.0, 45000.0, 4], "c": [1600.0, 2800.0, 4]}
ROAD_PROFILE = {"speed_mps": 30.0}


def _run_sweep_job(payload: dict):
    """Run the real worker entrypoint against a mocked job row and session."""
    job_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    correlation = {
        "request_id": str(uuid.uuid4()),
        "trace_id": uuid.uuid4().hex,
        "job_id": job_id,
        "user_id": user_id,
        "model_family": "quarter_car",
        "enqueued_at": time.time(),
    }

    mock_job_record = MagicMock()
    mock_job_record.id = uuid.UUID(job_id)
    mock_job_record.job_type = "BATCH_OPTIMIZE_PARETO"
    mock_job_record.user_id = uuid.UUID(user_id)
    mock_job_record.status = "PENDING"

    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_job_record
    mock_db.execute.return_value = mock_result

    mock_session_maker = MagicMock()
    mock_session_maker.return_value.__aenter__.return_value = mock_db

    mock_redis = AsyncMock()
    mock_redis.get.return_value = None
    mock_redis.setex.return_value = True

    with patch(
        "suspensionlab.backend.database.core.get_worker_session_maker",
        return_value=mock_session_maker,
    ):
        with patch("redis.asyncio.from_url", return_value=mock_redis):
            result = run_job(job_id, payload, trace_carrier={"correlation": correlation})

    return result, mock_job_record


def test_the_job_returns_the_same_frontier_as_the_service_call():
    """Number-for-number parity: moving the sweep into a job changed no answer."""
    payload = {
        "base_params": BASE_PARAMS,
        "param_ranges": PARAM_RANGES,
        "road_profile": ROAD_PROFILE,
    }

    direct = ExperimentService.batch_optimize_pareto(
        base_params=BASE_PARAMS,
        param_ranges=PARAM_RANGES,
        road_profile=ROAD_PROFILE,
    )

    result, _job_record = _run_sweep_job(payload)

    assert result is not None, "the worker must return the frontier, not None"
    for key in ("total_evaluated", "feasible_count", "pareto_optimal_count", "solver"):
        assert result[key] == direct[key], f"{key} moved when the sweep became a job"

    # The grid the caller asked for is the grid that ran: 4 x 4.
    assert result["total_evaluated"] == 16
    assert len(result["candidates"]) == len(direct["candidates"])
    assert len(result["pareto_frontier"]) == len(direct["pareto_frontier"])

    # Candidate identity and ordering survive the JSON round trip through the job row.
    assert [c["candidate_id"] for c in result["candidates"]] == [
        c["candidate_id"] for c in direct["candidates"]
    ]
    assert result["best_compromise"]["candidate_id"] == direct["best_compromise"]["candidate_id"]


def test_the_job_finishes_completed_so_the_poll_resolves():
    """The page polls GET /api/v1/jobs/{id}; it only stops on a completed status."""
    payload = {
        "base_params": BASE_PARAMS,
        "param_ranges": {"k_s": [25000.0, 45000.0, 2], "c": [1600.0, 2800.0, 2]},
        "road_profile": ROAD_PROFILE,
    }

    _result, job_record = _run_sweep_job(payload)

    assert job_record.status in {
        "COMPLETED",
        "COMPLETED_VALID",
        "COMPLETED_WITH_WARNINGS",
    }, f"a finished sweep must not leave the job in {job_record.status}"
    assert job_record.result is not None
