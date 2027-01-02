"""
backend/api/routes/experiment_routes.py
=======================================
API endpoints for Hypothesis-Driven Engineering Experiments & Optimization.

POST /api/v1/experiments/run            → Run 1-click experiment & persist object
GET  /api/v1/experiments                → List recent experiments
GET  /api/v1/experiments/{id}           → Get reproducible experiment by ID
POST /api/v1/experiments/{id}/retry     → Re-execute stored experiment definition & verify hash
POST /api/v1/experiments/compare        → Deep comparison: "Why is B better than A?"
POST /api/v1/experiments/batch-optimize → Batch optimization & multi-objective Pareto frontier
"""
from __future__ import annotations

import asyncio
import functools
import uuid

from typing import Any, Dict, List, Optional
import logging

logger = logging.getLogger(__name__)
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.core.compute_governance import bounded_run
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.security.auth import require_plan, verify_api_key
from suspensionlab.backend.services.experiment_service import ExperimentService
from suspensionlab.shared.models import PlanTier

router = APIRouter(prefix="/experiments", tags=["engineering-experiments"])

# Deep comparison is a Pro capability in the UI (app/compare/page.tsx). The
# server enforces the same tier so the page and the API cannot disagree.
_PRO_ONLY = [Depends(require_plan(PlanTier.PRO))]


class RunExperimentRequest(BaseModel):
    question: str = Field(..., description="Engineering question, e.g. 'What happens if I increase front roll stiffness by 10%?'")
    hypothesis: Optional[str] = Field(None, description="Physical hypothesis being evaluated")
    parent_setup: Optional[Dict[str, Any]] = Field(None, description="Baseline setup parameters")
    parameter_changes: Optional[Any] = Field(None, description="List or dictionary of parameter changes")
    road_profile: Optional[Dict[str, Any]] = Field(None, description="Excitation profile definition")
    author: Optional[str] = Field(None, description="Signee dynamics engineer name")
    clone_from: Optional[str] = Field(None, description="Cloned optimization candidate identifier")
    optimization_id: Optional[str] = Field(None, description="Parent optimization ID")


class CompareSetupsRequest(BaseModel):
    setup_a: Dict[str, Any] = Field(..., description="Setup A (Baseline) parameters")
    setup_b: Dict[str, Any] = Field(..., description="Setup B (Candidate) parameters")
    road_profile: Optional[Dict[str, Any]] = Field(None, description="Excitation profile definition")


class BatchOptimizeRequest(BaseModel):
    base_params: Optional[Dict[str, Any]] = Field(None, description="Base setup parameters")
    param_ranges: Optional[Dict[str, List[float]]] = Field(None, description="Parameter ranges for grid sweep e.g. {'k_s': [20000, 50000, 5]}")
    road_profile: Optional[Dict[str, Any]] = Field(None, description="Road excitation profile")


class BatchOptimizeAccepted(BaseModel):
    """A sweep is a job now. This is the receipt, not the frontier."""

    job_id: str
    status: str
    poll_url: str


@router.post("/run", status_code=status.HTTP_201_CREATED, dependencies=_PRO_ONLY)
async def run_experiment(
    req: RunExperimentRequest,
    user: dict = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Executes a 1-click experiment:
    clone setup → validate parameter → run simulation → calculate KPIs → check constraints → persist provenance → return result.
    """
    try:
        user_id = getattr(user, "user_id", str(user))
        team_id = getattr(user, "team_id", None)
        org_id = getattr(user, "organization_id", None)

        # ── Trial Governance: Check 7-day expiration & simulation quota ──
        from suspensionlab.backend.services.trial_service import TrialService
        trial = await TrialService.assert_trial_access(db, user, action="simulate", delta=1)

        res = await ExperimentService.run_experiment(
            db=db,
            user_id=str(user_id),
            team_id=str(team_id) if team_id else None,
            organization_id=str(org_id) if org_id else None,
            question=req.question,
            hypothesis=req.hypothesis,
            parent_setup=req.parent_setup,
            parameter_changes=req.parameter_changes,
            road_profile=req.road_profile,
            author=req.author,
            clone_from=req.clone_from,
            optimization_id=req.optimization_id,
        )
        if trial:
            await TrialService.record_trial_usage(db, user, action="simulate", delta=1)
        return res
    except HTTPException:
        raise
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as exc:
        logger.exception("Experiment simulation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Experiment simulation failed.")


@router.get("")
async def list_experiments(
    limit: int = 50,
    user: dict = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Lists recent experiments for the authenticated user/team."""
    user_id = getattr(user, "user_id", str(user))
    team_id = getattr(user, "team_id", None)
    experiments = await ExperimentService.list_experiments(
        db=db,
        user_id=str(user_id),
        team_id=str(team_id) if team_id else None,
        limit=limit,
    )
    return {
        "total": len(experiments),
        "experiments": experiments,
    }


@router.get("/{id}")
async def get_experiment(
    id: str,
    user: dict = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Retrieves reproducible experiment record by ID."""
    user_id = getattr(user, "user_id", str(user))
    team_id = getattr(user, "team_id", None)
    try:
        return await ExperimentService.get_experiment(
            db=db,
            exp_id=id,
            user_id=str(user_id),
            team_id=str(team_id) if team_id else None,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/{id}/retry")
async def retry_experiment(
    id: str,
    user: dict = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Re-executes an experiment from its stored definition and verifies mathematical reproducibility."""
    user_id = getattr(user, "user_id", str(user))
    team_id = getattr(user, "team_id", None)
    try:
        return await ExperimentService.retry_experiment(
            db=db,
            exp_id=id,
            user_id=str(user_id),
            team_id=str(team_id) if team_id else None,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/compare", dependencies=_PRO_ONLY)
async def compare_setups(
    req: CompareSetupsRequest,
    user: dict = Depends(verify_api_key),
):
    """
    Performs deep comparative analysis: 'WHY IS B BETTER THAN A?'.
    Returns What Changed, What Improved, What Got Worse, Causality Chain, Evidence, and Confidence.
    """
    try:
        return await bounded_run(
            functools.partial(
                ExperimentService.compare_setups,
                setup_a=req.setup_a,
                setup_b=req.setup_b,
                road_profile=req.road_profile,
            )
        )
    except Exception as exc:
        logger.exception("Comparison evaluation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Comparison evaluation failed.")


#: Strong references to in-process job tasks. A bare create_task result can be garbage
#: collected mid-run, which would leave a job row in RUNNING with nothing executing it.
_BACKGROUND_TASKS: set = set()


def _start_in_process(job_id: str, payload: Dict[str, Any], trace_carrier: Dict[str, Any]) -> None:
    """Run a job on the bounded compute pool when there is no queue to hand it to."""
    from suspensionlab.backend.workers.unified_worker import run_job

    loop = asyncio.get_running_loop()
    task = loop.create_task(bounded_run(run_job, job_id, payload, trace_carrier))
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


@router.post(
    "/batch-optimize",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BatchOptimizeAccepted,
    dependencies=_PRO_ONLY,
)
async def batch_optimize(
    req: BatchOptimizeRequest,
    user: dict = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Starts a multi-objective Pareto sweep and answers with the job, not the frontier.

    The sweep is 36 quarter-car solves by default. It used to run inside the request, so
    a slow host turned a working sweep into a 500 with no way to tell the two apart:
    on a free instance at 0.1 CPU the same work takes longer than the 30 s the edge
    worker waits, and the caller saw the edge's error page as if the app had failed.
    It now runs as a job and the caller polls `GET /api/v1/jobs/{job_id}` for the
    frontier, which is the same path the optimisation and simulation jobs use. A sweep
    that outlives its old deadline shows up as a job still running instead.
    """
    job_id = str(uuid.uuid4())
    payload: Dict[str, Any] = {
        "base_params": req.base_params or {},
        "param_ranges": req.param_ranges,
        "road_profile": req.road_profile,
    }

    raw_uid = getattr(user, "user_id", None) or (user.get("user_id") if isinstance(user, dict) else None)
    raw_team = getattr(user, "team_id", None) or (user.get("team_id") if isinstance(user, dict) else None)
    try:
        user_uuid = uuid.UUID(str(raw_uid)) if raw_uid else None
    except (ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid token subject.")
    team_uuid = None
    if raw_team:
        try:
            team_uuid = uuid.UUID(str(raw_team))
        except (ValueError, TypeError):
            team_uuid = None

    db.add(
        JobRecord(
            id=uuid.UUID(job_id),
            user_id=user_uuid,
            team_id=team_uuid,
            job_type="BATCH_OPTIMIZE_PARETO",
            status="PENDING",
            params=payload,
            profile=req.road_profile or {},
        )
    )
    await db.commit()

    trace_carrier: Dict[str, Any] = {}
    try:
        from opentelemetry.propagate import inject

        inject(trace_carrier)
    except Exception:  # tracing is optional; a job must not depend on it
        trace_carrier = {}

    try:
        from suspensionlab.backend.workers.task_queue import job_queue
        from suspensionlab.backend.workers.unified_worker import run_job

        await asyncio.to_thread(
            job_queue.enqueue,
            run_job,
            args=(job_id, payload, trace_carrier),
            job_id=job_id,
            result_ttl=86400,
            failure_ttl=86400,
        )
    except Exception as exc:
        logger.warning(
            "No queue for batch optimization (%s); running job %s on the bounded compute pool", exc, job_id
        )
        _start_in_process(job_id, payload, trace_carrier)

    return BatchOptimizeAccepted(
        job_id=job_id,
        status="PENDING",
        poll_url=f"/api/v1/jobs/{job_id}",
    )
