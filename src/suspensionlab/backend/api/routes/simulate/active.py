from fastapi import APIRouter, HTTPException, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from suspensionlab.backend.core.compute_governance import (
    record_simulation_usage,
    simulation_quota_admission,
)
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import verify_api_key, require_permission
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.services.simulation_service import SimulationService
from suspensionlab.shared.models import ActiveRequest
from pydantic import BaseModel
from typing import Any

router = APIRouter()

#: The two refusals a quota-gated solver route can answer, declared so a client can tell them
#: apart. They need opposite handling: 402 is terminal until the plan is upgraded or credits are
#: bought, while 429 is the per-account inline concurrency cap - another run of this account's is
#: still in flight - and is transient, safe to retry once that one finishes. It is not a
#: rate-limit window and retrying it immediately will not succeed.
_QUOTA_RESPONSES = {
    402: {
        "description": (
            "Monthly simulation quota reached. Terminal until the plan is upgraded or simulation "
            "credits are bought; the body names the count and the cap."
        )
    },
    429: {
        "description": (
            "Per-account inline concurrency cap: another run from this account is still in "
            "flight. Transient - retry once it finishes. Not a rate-limit window."
        )
    },
    403: {
        "description": (
            "The account behind the request could not be identified, so the concurrency lease "
            "could not be taken and no run was started. Nothing was charged. Permanent for this "
            "principal, not a retryable condition."
        )
    },
}
logger = logging.getLogger(__name__)

class JobResponse(BaseModel):
    job_id: str
    status: str

@router.post("/simulate/active", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED, responses=_QUOTA_RESPONSES)
async def simulate_active(
    payload: ActiveRequest,
    user: Any = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency),
    # No quota dependency, no in-handler check and no meter: at the monthly cap this route
    # accepted the job and the worker solved it. Checked here before any work, charged below
    # only once the job is accepted, so a malformed body or a refusal costs nothing.
    _quota: Any = Depends(simulation_quota_admission),
):
    try:
        job_id = await SimulationService.enqueue_simulation(
            user_id=user.user_id,
            plan=user.plan,
            job_type="SIMULATE_ACTIVE",
            payload=payload.model_dump(),
            db=db, team_id=getattr(user, "team_id", None),
            # The principal itself, so the evaluation budget is spent here too. This route carried
            # the monthly meter and no trial charge, so a TRIAL account ran active solves with
            # `simulation_run_count` unmoved.
            user=user,
        )
        # Accepted, so it is charged. Nothing above this line spends a run.
        await record_simulation_usage(db, str(user.user_id))
        return {"job_id": job_id, "status": "PENDING"}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Unhandled error in /simulate/active: %s", e)
        raise HTTPException(status_code=500, detail="Internal simulation error.")
