"""Run record sealing and conservation budget (ApexSim 2.0 spec sections 2.1, 4.1).

Stateless service layer: nothing here runs physics or touches frozen files. It checks the
claims a run makes about itself and seals them with a content hash so a number can be
traced and cannot drift silently.

Rules from the spec, enforced here:
* The budget must sum to the lap delta within 0.001 s, otherwise the result is an ERROR,
  never a budget.
* Every budget term must cite a sensitivity id (no orphan percentages).
* A run without a tire data source cannot be graded.
* A run is CORRELATED only with a logged lap and an achieved error within the stated
  tolerance; otherwise it is PREDICTION and cannot be exported as a result.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

CONSERVATION_TOL_S = 0.001


class BudgetTerm(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    subsystem: str = Field(min_length=1, max_length=80)
    delta_s: float
    change: str = Field(default="", max_length=160)
    sensitivity_id: Optional[str] = Field(default=None, max_length=80)


class BudgetRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    run_id: str = Field(min_length=1, max_length=80)
    reference_run_id: str = Field(min_length=1, max_length=80)
    delta_s: float
    terms: List[BudgetTerm] = Field(min_length=1, max_length=200)


class Correlation(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    logged_lap_id: str = Field(min_length=1, max_length=80)
    tolerance_s: float = Field(gt=0)
    achieved_s: float = Field(ge=0)


class RunRecordRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    run_id: str = Field(min_length=1, max_length=80)
    created_at: str = Field(min_length=1, max_length=40)
    track: Dict[str, Any]
    car: Dict[str, Any]
    setup: Dict[str, Any]
    models: Dict[str, Any]
    result: Dict[str, Any]
    tire_data_source: Optional[str] = Field(default=None, max_length=120)
    correlation: Optional[Correlation] = None
    provenance: List[str] = Field(default_factory=list, max_length=500)


def build_budget(req: BudgetRequest) -> Dict[str, Any]:
    missing = [t.subsystem for t in req.terms if not t.sensitivity_id]
    if missing:
        return {"ok": False, "error": "ORPHAN_TERMS",
                "detail": "every term must cite a sensitivity_id", "terms_without_id": missing}
    total = sum(t.delta_s for t in req.terms)
    check = abs(total - req.delta_s)
    if check > CONSERVATION_TOL_S:
        return {"ok": False, "error": "CONSERVATION_FAILED",
                "detail": f"terms sum to {total:.4f} s but the lap delta is {req.delta_s:.4f} s",
                "conservation_check_s": check, "tolerance_s": CONSERVATION_TOL_S}
    terms = sorted(req.terms, key=lambda t: -abs(t.delta_s))
    return {
        "ok": True, "run_id": req.run_id, "reference_run_id": req.reference_run_id,
        "delta_s": req.delta_s,
        "terms": [t.model_dump() for t in terms],
        "conservation_check_s": check, "tolerance_s": CONSERVATION_TOL_S,
    }


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def seal_run(req: RunRecordRequest) -> Dict[str, Any]:
    if not req.tire_data_source:
        return {"ok": False, "error": "NO_TIRE_DATA_SOURCE",
                "detail": "run cannot be graded without a tire data source label"}
    corr = req.correlation
    correlated = corr is not None and corr.achieved_s <= corr.tolerance_s
    body = {
        "run_id": req.run_id, "created_at": req.created_at, "track": req.track, "car": req.car,
        "setup": req.setup, "models": req.models, "result": req.result,
        "tire_data": req.tire_data_source,
        "label": "CORRELATED" if correlated else "PREDICTION",
        "correlation": corr.model_dump() if corr else None,
        "provenance": req.provenance,
    }
    digest = hashlib.sha256(_canonical(body)).hexdigest()
    return {"ok": True, "record": body, "sha256": digest,
            "export_allowed_as_result": correlated,
            "note": None if correlated else "PREDICTION: cannot be exported as a result until correlated"}


def verify_sealed(record: Dict[str, Any], sha256: str) -> bool:
    return hashlib.sha256(_canonical(record)).hexdigest() == sha256


def seal_budget(budget: Dict[str, Any]) -> Dict[str, Any]:
    return {"budget": budget, "sha256": hashlib.sha256(_canonical(budget)).hexdigest()}
