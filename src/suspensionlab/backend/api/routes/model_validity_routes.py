"""
backend/api/routes/model_validity_routes.py
============================================
Exposes the Model Validity & Confidence engine (Issue 16).

POST /api/v1/models/validity   → assess a ride or lap-sim model configuration
GET  /api/v1/models/validity/meta → check catalogue for UI tooltips
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from suspensionlab.physics.model_validity import (
    assess_lap_sim,
    assess_quarter_car,
)

router = APIRouter(prefix="/models", tags=["model-validity"])


class ValidityRequest(BaseModel):
    model: str = Field(..., description="'quarter_car' | 'lap_sim'")
    params: dict[str, Any] = Field(default_factory=dict)
    telemetry_correlation: Optional[float] = Field(
        None, ge=0.0, le=1.0,
        description="Optional model-to-telemetry correlation from a prior /telemetry/analyse run.",
    )


# Checks whose subject is what the model cannot represent, not what the caller supplied. The
# ride model's constant motion ratio is a property of the linear quarter-car: no parameter value
# can clear it, so it is a limitation of the model, not a verdict on the inputs. The UI reads
# this flag and stops treating it as "parameters outside physical/solver bounds".
_CAPABILITY_CHECKS = frozenset({"Nonlinear kinematics"})


def _with_scope(payload: dict[str, Any]) -> dict[str, Any]:
    """Tag each check as a capability limitation or an input condition."""
    for check in payload.get("checks", []):
        check["scope"] = "capability" if check.get("label") in _CAPABILITY_CHECKS else "input"
    return payload


@router.post("/validity")
async def model_validity(req: ValidityRequest):
    """
    Compute the MODEL VALIDITY score and checklist for a given model config.

    Returns {score, band, summary, checks[]} — render this next to every result.
    """
    if req.model == "quarter_car":
        report = assess_quarter_car(req.params, req.telemetry_correlation)
        # SL-10: the physics package is hash-frozen, so the validated-domain
        # check is appended here and the score recomputed with it.
        from suspensionlab.backend.services.ride_domain import assess_ride_domain
        from suspensionlab.physics.model_validity import ValidityCheck
        domain = assess_ride_domain(req.params)
        if domain is not None:
            report.checks.append(ValidityCheck(**domain))
            report.finalize()
    elif req.model == "lap_sim":
        report = assess_lap_sim(req.params, req.telemetry_correlation)
    else:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"Unknown model '{req.model}'. Supported: quarter_car, lap_sim.")

    # (#28) publish the score to Prometheus physics observability
    from suspensionlab.backend.observability import record_model_validity
    record_model_validity(report.model, report.score)

    return _with_scope(report.to_dict())


@router.get("/validity/meta")
async def validity_meta():
    """Static metadata describing status semantics for UI rendering."""
    return {
        "bands": {
            "High":   {"min_score": 80, "color": "#22c55e", "meaning": "Safe to base setup decisions on."},
            "Medium": {"min_score": 55, "color": "#f59e0b", "meaning": "Directionally useful; validate changes on the car."},
            "Low":    {"min_score": 0,  "color": "#ef4444", "meaning": "Conceptual only — do not use for race decisions."},
        },
        "statuses": {
            "pass": "Validated",
            "warn": "Approximation in effect",
            "fail": "Not supported by this model",
        },
    }
