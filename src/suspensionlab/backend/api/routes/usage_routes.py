"""
backend/api/routes/usage_routes.py
===================================
Simulation usage metering API (Tier A4).

GET /api/v1/usage -> the meter the solver gate actually refuses on.
Powers the in-app UsageBadge and any future billing reconciliation.

Two counters existed and disagreed. The gate (`solver_gate` -> `TrialService`) refuses a
trial account on the trial's own counter: `simulation_run_count` against
`simulation_run_limit`. This route reported the monthly counter from
`compute_governance` instead, which is a different scope: it counts only the routes that
carry `inline_compute_guard`, it resets with the calendar month, and a route that charges
the trial directly never touches it. Production showed 42/50 with 8 remaining while the
gate had already refused at 50/50, so the number the customer was shown was not the one
that stops them.

A trial account now reads its trial counter here, and a paid account keeps the monthly
plan quota, which is the counter its own gate reads.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency

from suspensionlab.backend.core.compute_governance import (
    SIM_QUOTAS,
    get_monthly_usage,
    monthly_usage_key,
)
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.backend.services.trial_service import TrialService
from suspensionlab.shared.models import canonical_plan

router = APIRouter(prefix="/usage", tags=["usage"])


def _utilization_pct(used: int, quota: int) -> float:
    return round(min(100.0, (used / quota) * 100.0), 1) if quota else 100.0


@router.get("")
async def get_usage(user: UserContext = Depends(verify_api_key), db: AsyncSession = Depends(get_db_dependency)):
    """Current usage for the authenticated principal, on the meter its gate reads."""
    month = monthly_usage_key(user.user_id).rsplit(":", 1)[-1]

    trial = await TrialService.get_trial_for_user(
        db, user_id=user.user_id, organization_id=getattr(user, "organization_id", None)
    )
    if trial is not None:
        trial_status = trial.to_dict()
        used = int(trial_status["simulation_run_count"])
        quota = int(trial_status["simulation_run_limit"])
        return {
            "meter": "trial",
            "month": month,
            "plan": str(user.plan),
            "sims_used": used,
            "quota": quota,
            "remaining": max(0, quota - used),
            "utilization_pct": _utilization_pct(used, quota),
            "trial_status": trial_status["status"],
            "trial_expires_at": trial_status["expires_at"],
            "days_remaining": trial_status["days_remaining"],
        }

    used = await get_monthly_usage(user.user_id, db=db)
    quota = SIM_QUOTAS.get(canonical_plan(user.plan), SIM_QUOTAS["FREE"])
    if used is None:
        # The counter could not be read. Reporting 0 here told a user at their limit that the
        # month was untouched, so the meter says it does not know instead.
        return {
            "meter": "monthly",
            "month": month,
            "plan": str(user.plan),
            "sims_used": None,
            "quota": quota,
            "remaining": None,
            "utilization_pct": None,
            "usage_available": False,
            "usage_unavailable_reason": (
                "The monthly usage counter could not be read, so this is not a zero."
            ),
        }
    return {
        "meter": "monthly",
        "month": month,
        "plan": str(user.plan),
        "sims_used": used,
        "quota": quota,
        "remaining": max(0, quota - used),
        "utilization_pct": _utilization_pct(used, quota),
        "usage_available": True,
    }
