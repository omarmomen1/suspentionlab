"""Pre-race brief: setup sheet, session-to-session comparison and ranked
change recommendations with an explicit confidence rule.

Design rules (OEM trust bar):
* Pure function of the evidence the caller supplies. No physics is run here and no
  number is invented: a recommendation exists only if the caller supplied a measured or
  simulated sensitivity for it.
* Every verdict states the rule that produced it. Too little data is reported as
  INSUFFICIENT_DATA, never as a guess.
* Anything not backed by logged laps on BOTH sessions is labelled PREDICTION.
"""
from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_LAPS = 500
MAX_PARAMS = 200
MAX_SENS = 100
CHANGED_REL_TOL = 1e-9

# Confidence rule (documented in the response as `rule`).
HIGH_MIN_RUNS, HIGH_MIN_SNR = 5, 3.0
MED_MIN_RUNS, MED_MIN_SNR = 3, 2.0
NOISE_Z = 2.0
MIN_LAPS_FOR_VERDICT = 3

CONFIDENCE_RULE = (
    f"HIGH: n_runs>={HIGH_MIN_RUNS} and |effect|/std>={HIGH_MIN_SNR}. "
    f"MEDIUM: n_runs>={MED_MIN_RUNS} and |effect|/std>={MED_MIN_SNR}. "
    "LOW: anything else with a stated effect. INSUFFICIENT_DATA: no repeat-run spread supplied."
)
VERDICT_RULE = (
    f"Welch z = |mean difference| / standard error. WITHIN_NOISE if z<{NOISE_Z}. "
    f"INSUFFICIENT_DATA if either session has fewer than {MIN_LAPS_FOR_VERDICT} laps."
)


class ParamValue(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    value: float
    unit: str = Field(default="", max_length=24)


class SessionEvidence(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    label: str = Field(max_length=80)
    source: str = Field(default="PREDICTION", description="LOGGED or PREDICTION")
    setup: Dict[str, ParamValue] = Field(default_factory=dict)
    laps_s: List[float] = Field(default_factory=list)

    @field_validator("source")
    @classmethod
    def _source(cls, v: str) -> str:
        v = v.upper()
        if v not in ("LOGGED", "PREDICTION"):
            raise ValueError("source must be LOGGED or PREDICTION")
        return v

    @field_validator("setup")
    @classmethod
    def _setup(cls, v):
        if len(v) > MAX_PARAMS:
            raise ValueError(f"at most {MAX_PARAMS} parameters")
        return v

    @field_validator("laps_s")
    @classmethod
    def _laps(cls, v):
        if len(v) > MAX_LAPS:
            raise ValueError(f"at most {MAX_LAPS} laps")
        if any(x <= 0 for x in v):
            raise ValueError("lap times must be positive seconds")
        return v


class Sensitivity(BaseModel):
    """Effect of one concrete change on lap time. delta_lap_s < 0 means faster."""
    model_config = ConfigDict(allow_inf_nan=False)
    parameter: str = Field(max_length=80)
    change: str = Field(max_length=160)
    delta_lap_s: float
    n_runs: int = Field(ge=0, le=100000)
    std_s: Optional[float] = Field(default=None, ge=0)
    source: str = Field(default="PREDICTION")
    evidence_id: Optional[str] = Field(default=None, max_length=80)

    @field_validator("source")
    @classmethod
    def _source(cls, v: str) -> str:
        v = v.upper()
        if v not in ("LOGGED", "PREDICTION"):
            raise ValueError("source must be LOGGED or PREDICTION")
        return v


class PreRaceBriefRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    event: str = Field(default="", max_length=120)
    track: str = Field(default="", max_length=120)
    baseline: SessionEvidence
    candidate: SessionEvidence
    sensitivities: List[Sensitivity] = Field(default_factory=list)

    @field_validator("sensitivities")
    @classmethod
    def _sens(cls, v):
        if len(v) > MAX_SENS:
            raise ValueError(f"at most {MAX_SENS} sensitivities")
        return v


def _lap_stats(laps: List[float]) -> Dict[str, Any]:
    n = len(laps)
    if n == 0:
        return {"n": 0, "best_s": None, "mean_s": None, "std_s": None}
    return {
        "n": n,
        "best_s": min(laps),
        "mean_s": statistics.fmean(laps),
        "std_s": statistics.stdev(laps) if n > 1 else None,
    }


def _setup_sheet(base: SessionEvidence, cand: SessionEvidence) -> List[Dict[str, Any]]:
    rows = []
    for name in sorted(set(base.setup) | set(cand.setup)):
        b, c = base.setup.get(name), cand.setup.get(name)
        unit = (c or b).unit if (c or b) else ""
        if b is None or c is None:
            rows.append({"parameter": name, "unit": unit, "baseline": b.value if b else None,
                         "candidate": c.value if c else None, "delta": None, "changed": True,
                         "note": "present in only one session"})
            continue
        if b.unit and c.unit and b.unit != c.unit:
            rows.append({"parameter": name, "unit": f"{b.unit} vs {c.unit}", "baseline": b.value,
                         "candidate": c.value, "delta": None, "changed": True,
                         "note": "unit mismatch, delta not computed"})
            continue
        d = c.value - b.value
        changed = abs(d) > CHANGED_REL_TOL * max(1.0, abs(b.value))
        rows.append({"parameter": name, "unit": unit, "baseline": b.value, "candidate": c.value,
                     "delta": d, "changed": changed})
    return rows


def _compare(base: SessionEvidence, cand: SessionEvidence) -> Dict[str, Any]:
    sb, sc = _lap_stats(base.laps_s), _lap_stats(cand.laps_s)
    out: Dict[str, Any] = {"baseline": sb, "candidate": sc, "rule": VERDICT_RULE}
    if sb["n"] < MIN_LAPS_FOR_VERDICT or sc["n"] < MIN_LAPS_FOR_VERDICT:
        out.update(verdict="INSUFFICIENT_DATA", mean_delta_s=None, z=None,
                   reason=f"need at least {MIN_LAPS_FOR_VERDICT} laps in each session")
        return out
    delta = sc["mean_s"] - sb["mean_s"]
    se = math.sqrt((sb["std_s"] ** 2) / sb["n"] + (sc["std_s"] ** 2) / sc["n"])
    if se == 0:
        z = math.inf if delta != 0 else 0.0
    else:
        z = abs(delta) / se
    if z < NOISE_Z:
        verdict = "WITHIN_NOISE"
    else:
        verdict = "FASTER" if delta < 0 else "SLOWER"
    out.update(verdict=verdict, mean_delta_s=delta, standard_error_s=se,
               z=None if math.isinf(z) else z, reason=None)
    return out


def _confidence(s: Sensitivity) -> Dict[str, Any]:
    if s.std_s is None:
        return {"level": "INSUFFICIENT_DATA", "snr": None,
                "why": "no repeat-run spread supplied, so the effect cannot be separated from noise"}
    if s.std_s == 0:
        snr = math.inf if s.delta_lap_s != 0 else 0.0
    else:
        snr = abs(s.delta_lap_s) / s.std_s
    if s.n_runs >= HIGH_MIN_RUNS and snr >= HIGH_MIN_SNR:
        level = "HIGH"
    elif s.n_runs >= MED_MIN_RUNS and snr >= MED_MIN_SNR:
        level = "MEDIUM"
    else:
        level = "LOW"
    return {"level": level, "snr": None if math.isinf(snr) else snr,
            "why": f"n_runs={s.n_runs}, |effect|/std={'inf' if math.isinf(snr) else round(snr, 2)}"}


_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INSUFFICIENT_DATA": 3}


def build_brief(req: PreRaceBriefRequest) -> Dict[str, Any]:
    comparison = _compare(req.baseline, req.candidate)
    recs = []
    for s in req.sensitivities:
        conf = _confidence(s)
        recs.append({
            "parameter": s.parameter, "change": s.change,
            "expected_delta_lap_s": s.delta_lap_s,
            "direction": "FASTER" if s.delta_lap_s < 0 else ("SLOWER" if s.delta_lap_s > 0 else "NEUTRAL"),
            "confidence": conf, "label": "LOGGED" if s.source == "LOGGED" else "PREDICTION",
            "evidence_id": s.evidence_id,
        })
    # Only changes expected to be faster are recommended; slower or neutral are listed as avoid.
    do = [r for r in recs if r["direction"] == "FASTER"]
    avoid = [r for r in recs if r["direction"] == "SLOWER"]
    do.sort(key=lambda r: (_RANK[r["confidence"]["level"]], r["expected_delta_lap_s"]))
    avoid.sort(key=lambda r: -r["expected_delta_lap_s"])
    all_logged = req.baseline.source == "LOGGED" and req.candidate.source == "LOGGED"
    first = next((r for r in do if r["confidence"]["level"] != "INSUFFICIENT_DATA"), None)
    return {
        "event": req.event, "track": req.track,
        "label": "LOGGED" if all_logged else "PREDICTION",
        "setup_sheet": {
            "baseline_label": req.baseline.label, "candidate_label": req.candidate.label,
            "rows": _setup_sheet(req.baseline, req.candidate),
        },
        "session_comparison": comparison,
        "recommendations": {
            "change_first": first,
            "do": do, "avoid": avoid,
            "confidence_rule": CONFIDENCE_RULE,
            "reason_empty": None if recs else "no sensitivities supplied; none are invented",
        },
    }


# ── Weekend plan (ApexSim spec section 7 output shape) ───────────────────────

OBJECTIVES = ("quali", "race", "wet")


class SetupOutcome(BaseModel):
    """Lap-time evidence for one named setup under one objective."""
    model_config = ConfigDict(allow_inf_nan=False)
    setup: str = Field(min_length=1, max_length=80)
    objective: str
    lap_s: float = Field(gt=0)            # representative lap (quali) or mean race-pace lap
    n_laps: int = Field(ge=0, le=100000)
    source: str = "PREDICTION"

    @field_validator("objective")
    @classmethod
    def _obj(cls, v):
        v = v.lower()
        if v not in OBJECTIVES:
            raise ValueError(f"objective must be one of {OBJECTIVES}")
        return v

    @field_validator("source")
    @classmethod
    def _src(cls, v):
        v = v.upper()
        if v not in ("LOGGED", "PREDICTION"):
            raise ValueError("source must be LOGGED or PREDICTION")
        return v


class ChangeCost(BaseModel):
    """A concrete change with its expected gain and the garage time it costs."""
    model_config = ConfigDict(allow_inf_nan=False)
    change: str = Field(min_length=1, max_length=160)
    delta_lap_s: float
    minutes: float = Field(gt=0, le=600)
    confidence: str = "LOW"

    @field_validator("confidence")
    @classmethod
    def _c(cls, v):
        v = v.upper()
        if v not in ("HIGH", "MEDIUM", "LOW", "INSUFFICIENT_DATA"):
            raise ValueError("bad confidence")
        return v


class WeekendPlanRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    outcomes: List[SetupOutcome] = Field(max_length=300)
    changes: List[ChangeCost] = Field(default_factory=list, max_length=100)


def build_weekend_plan(req: WeekendPlanRequest) -> Dict[str, Any]:
    plan: Dict[str, Any] = {}
    for obj in OBJECTIVES:
        rows = [o for o in req.outcomes if o.objective == obj]
        if not rows:
            plan[obj] = {"status": "NO_DATA", "setups": []}
            continue
        best = min(rows, key=lambda o: o.lap_s)
        plan[obj] = {
            "status": "OK",
            "pick": best.setup,
            "pick_label": "LOGGED" if best.source == "LOGGED" else "PREDICTION",
            "setups": [
                {"setup": o.setup, "lap_s": o.lap_s, "trade_vs_pick_s": o.lap_s - best.lap_s,
                 "n_laps": o.n_laps, "label": "LOGGED" if o.source == "LOGGED" else "PREDICTION"}
                for o in sorted(rows, key=lambda o: o.lap_s)
            ],
        }
    # Trade between objectives for the same setup, only where both are supplied.
    names = sorted({o.setup for o in req.outcomes})
    cross = []
    for n in names:
        by = {o.objective: o for o in req.outcomes if o.setup == n}
        if "quali" in by and "race" in by:
            cross.append({"setup": n, "quali_lap_s": by["quali"].lap_s, "race_lap_s": by["race"].lap_s})
    useful = [c for c in req.changes if c.delta_lap_s < 0]
    useful.sort(key=lambda c: c.delta_lap_s / c.minutes)  # most seconds gained per garage minute first
    best_per_minute = [
        {"change": c.change, "delta_lap_s": c.delta_lap_s, "minutes": c.minutes,
         "gain_s_per_garage_minute": -c.delta_lap_s / c.minutes, "confidence": c.confidence}
        for c in useful[:2]
    ]
    return {
        "plan": plan, "same_setup_quali_vs_race": cross, "two_changes_per_garage_minute": best_per_minute,
        "note": "Only supplied evidence is ranked; objectives with no outcomes report NO_DATA.",
    }
