from fastapi import APIRouter, HTTPException, Depends, Request
import json
import asyncio
from sqlalchemy import update
try:
    import redis.asyncio as aioredis
except ImportError:
    aioredis = None  # type: ignore[assignment]
from suspensionlab.shared.models import JobResponse, MonteCarloRequest
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.job import JobRecord
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from opentelemetry.propagate import inject

from suspensionlab.backend.core.compute_governance import (
    record_simulation_usage,
    simulation_quota_admission,
)
from suspensionlab.backend.security.auth import require_permission
from suspensionlab.backend.security.permissions import Permission
from typing import Any

router = APIRouter()

@router.post("/simulate/monte-carlo", response_model=JobResponse, status_code=202)
async def simulate_monte_carlo(
    payload: MonteCarloRequest,
    user: Any = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency),
    # This route charged neither budget: `assert_can_run_job` below is a concurrency gate, not a
    # meter, so a monte-carlo run advanced no counter for anybody - a TRIAL account's evaluation
    # allowance and a paid account's monthly allowance were both unlimited here. The monthly half
    # now arrives the way it does on /simulate/active: refused at the cap before the body is parsed,
    # charged once the job is accepted, so a malformed body or a refusal costs nothing.
    _quota: Any = Depends(simulation_quota_admission),
):
    from suspensionlab.backend.services.quota import assert_can_run_job
    await assert_can_run_job(user, db)

    from suspensionlab.backend.services.simulation_service import SimulationService
    try:
        job_id = await SimulationService.enqueue_simulation(
            user_id=user.user_id,
            plan=user.plan,
            job_type="MONTE_CARLO_QUARTER",
            payload=payload.model_dump(),
            db=db,
            team_id=getattr(user, "team_id", None),
            # The principal itself, so the evaluation budget is spent here too. `assert_can_run_job`
            # is a concurrency gate, not a meter: before this, a TRIAL account ran monte-carlo
            # without either counter moving.
            user=user,
        )
        # Accepted, so the month is charged. Nothing above this line spends a run.
        await record_simulation_usage(db, str(user.user_id))
        return JobResponse(job_id=job_id, status="PENDING")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal simulation error.")
