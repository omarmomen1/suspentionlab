from fastapi import APIRouter, HTTPException, Depends, status, Response
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import require_permission, UserContext
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.core.compute_timeout import run_with_timeout
from suspensionlab.backend.services.simulation_service import SimulationService
from suspensionlab.shared.models import SimulateRequest
from pydantic import BaseModel

router = APIRouter()
logger = logging.getLogger(__name__)

class JobResponse(BaseModel):
    job_id: str
    status: str
    result: dict | None = None
    error: str | None = None

@router.post("/simulate", response_model=JobResponse, status_code=status.HTTP_200_OK)
async def simulate(
    payload: SimulateRequest,
    response: Response,
    user: UserContext = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency)
):
    # The client's own name for this run, if it sent one. Nothing here invents it: without it
    # the route behaves exactly as before.
    client_run_id = (payload.client_run_id or "").strip() or None

    # A retry that carries the id of a run that already exists is answered with that run. The
    # meter is not touched: this request is not a new run, and charging it would bill twice
    # for one solve.
    if client_run_id:
        existing = await SimulationService.find_by_client_run_id(db, str(user.user_id), client_run_id)
        if existing:
            logger.info(
                "simulate: client run id %s already produced job %s (%s)",
                client_run_id, existing["job_id"], existing["status"],
            )
            return JobResponse(
                job_id=existing["job_id"],
                status=existing.get("status", "COMPLETED"),
                result=existing.get("result"),
                error=existing.get("error"),
            )

    try:
        # Pass B: record usage (Redis primary, DB fallback) so the meter reflects actual runs.
        from suspensionlab.backend.core.compute_governance import meter_simulation
        await meter_simulation(db, str(user.user_id), str(getattr(user, "plan", "FREE")))
        try:
            job_res = await run_with_timeout(
                "apexsim.simulate",
                SimulationService.execute_or_enqueue(
                    user_id=user.user_id,
                    plan=user.plan,
                    job_type="SIMULATE_QUARTER",
                    payload=payload.model_dump(),
                    db=db,
                    team_id=getattr(user, "team_id", None),
                    client_run_id=client_run_id,
                ),
            )
        except HTTPException:
            # The caller ran out of patience while the run itself did not. Answering with an
            # error for a job that exists and is still going is the defect this route had:
            # the run completes, the meter has already moved, and the person is told it
            # failed. If the id names a job, answer with that job instead.
            if not client_run_id:
                raise
            reconciled = await SimulationService.find_by_client_run_id(
                db, str(user.user_id), client_run_id
            )
            if reconciled is None:
                raise
            logger.warning(
                "simulate: answered with job %s (%s) after the request exceeded its ceiling",
                reconciled["job_id"], reconciled.get("status"),
            )
            if reconciled.get("status") in ("PENDING", "QUEUED", "RUNNING"):
                response.status_code = status.HTTP_202_ACCEPTED
            return JobResponse(
                job_id=reconciled["job_id"],
                status=reconciled.get("status", "PENDING"),
                result=reconciled.get("result"),
                error=reconciled.get("error"),
            )
        if job_res.get("status") == "PENDING":
            response.status_code = status.HTTP_202_ACCEPTED
        return JobResponse(
            job_id=job_res["job_id"],
            status=job_res.get("status", "COMPLETED"),
            result=job_res.get("result"),
            error=job_res.get("error"),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Unhandled error in /simulate: %s", e)
        raise HTTPException(status_code=500, detail="Internal simulation error.")
