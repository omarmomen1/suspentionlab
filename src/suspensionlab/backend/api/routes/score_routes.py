"""
backend/api/routes/score_routes.py
===================================
Setup Score fleet benchmark API (Tier A1).

POST /api/v1/scores/submit     → score a setup, opt in to the anonymous fleet
GET /api/v1/scores/percentile  → fleet percentile for a given score

Privacy: submitted rows contain NO user/team identifiers — only vehicle class,
score components, and a timestamp. A submission cannot be traced back to its
author; that guarantee is what makes engineers willing to opt in.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.setup_score import SetupScore
from suspensionlab.physics.setup_score import compute_setup_score
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.backend.security.rate_limit import RateLimiter

router = APIRouter(prefix="/scores", tags=["setup-score"])

# Reference values used only when the caller does not supply the run's own. Always reported back.
REFERENCE_STATIC_LOAD_N = 3500.0
REFERENCE_TRAVEL_WINDOW_MM = 60.0

VEHICLE_CLASSES = ("road", "track", "gt", "rally", "offroad", "formula")


class SubmitScoreRequest(BaseModel):
    vehicle_class: str = Field(..., description="road|track|gt|rally|offroad|formula")
    rms_body_accel_ms2: float = Field(..., ge=0)
    rms_tire_load_var_n: float = Field(..., ge=0)
    peak_susp_travel_mm: float = Field(..., ge=0)
    static_load_per_corner_n: Optional[float] = Field(None, gt=0, description="The run's own static tire load. When omitted a reference value is used and reported under assumptions.")
    travel_window_mm: Optional[float] = Field(None, gt=0, description="The run's own working travel window. When omitted a reference value is used and reported under assumptions.")
    submit_to_fleet: bool = Field(
        False,
        description="Only when true is the score stored in the anonymous fleet benchmark. Scoring alone never writes a row.",
    )


async def _percentile(db: AsyncSession, vehicle_class: str, score: float) -> tuple[float, int]:
    """Fraction of the class fleet scoring strictly below `score`."""
    total_q = await db.execute(
        select(func.count())
        .select_from(SetupScore)
        .where(SetupScore.vehicle_class == vehicle_class)
    )
    total = int(total_q.scalar_one() or 0)
    if total == 0:
        return 0.0, 0
    below_q = await db.execute(
        select(func.count())
        .select_from(SetupScore)
        .where(SetupScore.vehicle_class == vehicle_class, SetupScore.score < score)
    )
    below = int(below_q.scalar_one() or 0)
    return round((below / total) * 100.0, 1), total


@router.post("/submit")
async def submit_score(
    req: SubmitScoreRequest,
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Score a setup and (implicitly) add it to the anonymous fleet benchmark.

    No solver runs here: `compute_setup_score` is arithmetic over the numbers the caller
    sent. The quarter-car page fires this from a badge after every simulation
    (frontend/components/SetupScoreBadge.tsx), so charging a run here would bill a second
    trial run for one click and then refuse the badge on a page the user is still reading.
    """
    if req.vehicle_class not in VEHICLE_CLASSES:
        raise HTTPException(status_code=400, detail=f"vehicle_class must be one of {VEHICLE_CLASSES}.")

    assumptions = []
    static_load = req.static_load_per_corner_n
    if static_load is None:
        static_load = REFERENCE_STATIC_LOAD_N
        assumptions.append({"name": "static tire load", "value": static_load, "unit": "N"})
    travel_window = req.travel_window_mm
    if travel_window is None:
        travel_window = REFERENCE_TRAVEL_WINDOW_MM
        assumptions.append({"name": "travel window", "value": travel_window, "unit": "mm"})

    result = compute_setup_score(
        rms_body_accel_ms2=req.rms_body_accel_ms2,
        rms_tire_load_var_n=req.rms_tire_load_var_n,
        peak_susp_travel_mm=req.peak_susp_travel_mm,
        static_load_per_corner_n=static_load,
        travel_window_mm=travel_window,
    )

    payload = result.to_dict()
    payload["vehicle_class"] = req.vehicle_class
    payload["assumptions"] = assumptions
    if not req.submit_to_fleet:
        # Scoring is read-only. No fleet row is written and no percentile is claimed.
        payload.update({"percentile": None, "fleet_size": None, "submitted": False, "message": None})
        return payload

    db.add(SetupScore(
        vehicle_class=req.vehicle_class,
        score=result.score,
        comfort=result.components.comfort,
        grip=result.components.grip,
        control=result.components.control,
    ))
    await db.commit()

    percentile, fleet_size = await _percentile(db, req.vehicle_class, result.score)
    payload.update({
        "submitted": True,
        "percentile": percentile if fleet_size > 1 else None,
        "fleet_size": fleet_size,
        "message": (
            f"Your setup beats {percentile:.0f}% of the {req.vehicle_class} fleet."
            if fleet_size > 1 else "First submission in this class, no fleet to compare against yet."
        ),
    })
    return payload


@router.get("/percentile")
async def get_percentile(
    vehicle_class: str = Query(...),
    score: float = Query(..., ge=0.0, le=100.0),
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Fleet percentile for a hypothetical score without submitting."""
    if vehicle_class not in VEHICLE_CLASSES:
        raise HTTPException(status_code=400, detail=f"vehicle_class must be one of {VEHICLE_CLASSES}.")
    percentile, fleet_size = await _percentile(db, vehicle_class, score)
    return {"vehicle_class": vehicle_class, "score": score, "percentile": percentile, "fleet_size": fleet_size}
