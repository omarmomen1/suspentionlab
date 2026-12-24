"""
backend/api/routes/twin_lap_routes.py
=====================================
Twin — fit the lap model to the customer's own lap, then prove it on a lap it never saw.

Endpoints
---------
GET  /twin/parameters   The parameters Twin reports on, with units and plausible ranges.
POST /twin/analyse      Fit on a reference lap, score the blind lap, answer setup what-ifs.

One request is one solver run: the fit and every what-if in the body are answered together, so a
customer's session costs one metered unit rather than one per click. The route is stateless —
the same body always produces the same ``run_hash`` and the same numbers.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from suspensionlab.backend.api.routes.solver_gate import solver_gate
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.physics.twin import (
    BLIND_ERROR_REFUSAL_S,
    FIT_PARAMETERS,
    REPORTED_PARAMETERS,
    SETUP_PARAMETERS,
    TwinLap,
    declared_vehicle_params,
    fit_twin,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/twin", tags=["twin"])

#: A lap is at most this many samples. A 200 Hz log of a 10-minute session is 120k rows; Twin
#: only needs enough to define the path and the trace, and an unbounded body is a memory hazard.
MAX_SAMPLES = 200_000


class LapPayload(BaseModel):
    """One logged lap. Speed may be given in m/s or km/h, but not both."""

    name: str = Field(default="lap", max_length=120)
    time_s: List[float]
    speed_ms: Optional[List[float]] = None
    speed_kmh: Optional[List[float]] = None
    lat_g: Optional[List[float]] = None
    x_m: Optional[List[float]] = None
    y_m: Optional[List[float]] = None
    z_m: Optional[List[float]] = None
    distance_m: Optional[List[float]] = None
    source: str = Field(default="upload", max_length=200)

    @model_validator(mode="after")
    def _check(self) -> "LapPayload":
        if len(self.time_s) > MAX_SAMPLES:
            raise ValueError(f"lap has {len(self.time_s)} samples; the limit is {MAX_SAMPLES}")
        if (self.speed_ms is None) == (self.speed_kmh is None):
            raise ValueError("supply exactly one of speed_ms or speed_kmh")
        speed = self.speed_ms if self.speed_ms is not None else self.speed_kmh
        for channel, values in (
            ("speed", speed),
            ("lat_g", self.lat_g),
            ("x_m", self.x_m),
            ("y_m", self.y_m),
            ("z_m", self.z_m),
            ("distance_m", self.distance_m),
        ):
            if values is not None and len(values) != len(self.time_s):
                raise ValueError(
                    f"channel '{channel}' has {len(values)} samples but time has {len(self.time_s)}"
                )
        if (self.x_m is None) != (self.y_m is None):
            raise ValueError("x_m and y_m must be supplied together")
        return self

    def to_lap(self) -> TwinLap:
        speed = self.speed_ms if self.speed_ms is not None else [v / 3.6 for v in self.speed_kmh]
        return TwinLap.from_channels(
            name=self.name,
            time_s=self.time_s,
            speed_ms=speed,
            lat_g=self.lat_g,
            x_m=self.x_m,
            y_m=self.y_m,
            z_m=self.z_m,
            distance_m=self.distance_m,
            source=self.source,
        )


class WhatIfRequest(BaseModel):
    changes: Dict[str, float] = Field(
        description=f"Setup changes by model field name. Allowed: {', '.join(SETUP_PARAMETERS)}"
    )


class TwinAnalyseRequest(BaseModel):
    reference: LapPayload
    blind: LapPayload
    vehicle: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Declared car, by LapSimVehicleParams field name. Missing fields keep the "
        "model's class-typical defaults, which the response reports as declared.",
    )
    fit_parameters: List[str] = Field(default=["mu_0"])
    n_points: int = Field(default=600, ge=120, le=2000)
    what_ifs: List[WhatIfRequest] = Field(default_factory=list)


@router.get("/parameters", dependencies=[Depends(verify_api_key)])
def twin_parameters() -> Dict[str, Any]:
    """The catalogue a client needs to build the parameter table and the what-if form."""
    return {
        "reported": [
            {"name": name, "unit": unit, "plausible_range": span, "label": label}
            for name, unit, span, label, _reason in REPORTED_PARAMETERS
        ],
        "fittable": [{"name": n, "unit": u, "lower": lo, "upper": hi, "label": label} for n, u, lo, hi, label in FIT_PARAMETERS],
        "setup": list(SETUP_PARAMETERS),
        "blind_error_refusal_s": BLIND_ERROR_REFUSAL_S,
    }


@router.post("/analyse", dependencies=[Depends(solver_gate)])
def twin_analyse(payload: TwinAnalyseRequest) -> Dict[str, Any]:
    """Fit to the reference lap, score the blind lap, and answer the requested what-ifs."""
    try:
        reference = payload.reference.to_lap()
        blind = payload.blind.to_lap()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        declared = declared_vehicle_params(**(payload.vehicle or {}))
    except AttributeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        fit = fit_twin(
            reference,
            blind,
            declared,
            fit_parameters=tuple(payload.fit_parameters),
            n_points=payload.n_points,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = fit.to_dict(with_trace=True)
    result["what_ifs"] = [fit.what_if(dict(w.changes)).to_dict() for w in payload.what_ifs]
    return result
