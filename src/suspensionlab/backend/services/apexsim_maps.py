"""Wave 23: aero ride-height map and tire load sensitivity as service-layer wrappers.

STANDALONE CALCULATORS. Neither function feeds the lap solver. The ApexSim engine has
its own Magic Formula tire model (`apexsim/tire_model.py`, ASSUMED_DEFAULT, with load
sensitivity) and, from wave 27, an optional manifest `aero_map`. Results here are an
interpolation of the caller's table and must not be read as what the engine will do.

Nothing here touches the frozen lap physics. The caller supplies the map or curve
and its source; this module interpolates it, refuses to extrapolate, and labels every
output with that source. No coefficient, grip value or lap time is invented.
"""
from __future__ import annotations

import math
from typing import List, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

STANDALONE_NOTE = ("STANDALONE_CALCULATOR: interpolates only the table you supplied. "
                   "Not the lap engine's tire model or aero map; no lap time is derived from it.")

SourceKind = Literal["CFD", "WIND_TUNNEL", "TIRE_TEST", "PUBLISHED", "USER_SUPPLIED"]
_MAX_AXIS = 25


def _finite(vals, name):
    if any((not isinstance(v, (int, float))) or not math.isfinite(v) for v in vals):
        raise ValueError(f"{name} must be finite numbers")
    return vals


def _increasing(vals, name):
    _finite(vals, name)
    if any(b <= a for a, b in zip(vals, vals[1:])):
        raise ValueError(f"{name} must be strictly increasing")
    return vals


class AeroMap(BaseModel):
    source: str = Field(min_length=3, max_length=200)
    source_kind: SourceKind
    front_rh_mm: List[float] = Field(min_length=2, max_length=_MAX_AXIS)
    rear_rh_mm: List[float] = Field(min_length=2, max_length=_MAX_AXIS)
    cl: List[List[float]]
    cd: List[List[float]]
    front_balance_pct: List[List[float]] | None = None

    @field_validator("front_rh_mm", "rear_rh_mm")
    @classmethod
    def _axes(cls, v, info):
        return _increasing(v, info.field_name)

    @model_validator(mode="after")
    def _shapes(self):
        shape = (len(self.front_rh_mm), len(self.rear_rh_mm))
        for name in ("cl", "cd", "front_balance_pct"):
            g = getattr(self, name)
            if g is None:
                continue
            if len(g) != shape[0] or any(len(r) != shape[1] for r in g):
                raise ValueError(f"{name} must be {shape[0]} rows (front rh) x {shape[1]} columns (rear rh)")
            _finite([x for r in g for x in r], name)
        return self


class AeroPoint(BaseModel):
    front_rh_mm: float
    rear_rh_mm: float
    speed_mps: float | None = Field(default=None, ge=0, le=150)


class AeroMapRequest(BaseModel):
    aero_map: AeroMap
    points: List[AeroPoint] = Field(min_length=1, max_length=200)
    reference_area_m2: float | None = Field(default=None, gt=0, le=20)
    air_density_kg_m3: float = Field(default=1.225, gt=0.3, le=1.6)


def _bilinear(xs, ys, grid, x, y):
    def idx(ax, v):
        for i in range(len(ax) - 1):
            if ax[i] <= v <= ax[i + 1]:
                return i
        return None
    i, j = idx(xs, x), idx(ys, y)
    if i is None or j is None:
        return None
    tx = (x - xs[i]) / (xs[i + 1] - xs[i])
    ty = (y - ys[j]) / (ys[j + 1] - ys[j])
    v = (grid[i][j] * (1 - tx) * (1 - ty) + grid[i + 1][j] * tx * (1 - ty)
         + grid[i][j + 1] * (1 - tx) * ty + grid[i + 1][j + 1] * tx * ty)
    d_front = ((grid[i + 1][j] - grid[i][j]) * (1 - ty) + (grid[i + 1][j + 1] - grid[i][j + 1]) * ty) / (xs[i + 1] - xs[i])
    d_rear = ((grid[i][j + 1] - grid[i][j]) * (1 - tx) + (grid[i + 1][j + 1] - grid[i + 1][j]) * tx) / (ys[j + 1] - ys[j])
    return v, d_front, d_rear


def evaluate_aero_map(req: AeroMapRequest) -> dict:
    m = req.aero_map
    rows = []
    for p in req.points:
        row = {"front_rh_mm": p.front_rh_mm, "rear_rh_mm": p.rear_rh_mm}
        cl = _bilinear(m.front_rh_mm, m.rear_rh_mm, m.cl, p.front_rh_mm, p.rear_rh_mm)
        if cl is None:
            row.update(status="OUT_OF_MAP", note="Outside the supplied map. Not extrapolated.")
            rows.append(row)
            continue
        cd = _bilinear(m.front_rh_mm, m.rear_rh_mm, m.cd, p.front_rh_mm, p.rear_rh_mm)
        row.update(status="OK", cl=cl[0], cd=cd[0], dcl_per_mm_front=cl[1], dcl_per_mm_rear=cl[2],
                   cl_over_cd=(cl[0] / cd[0]) if cd[0] else None)
        if m.front_balance_pct is not None:
            row["front_balance_pct"] = _bilinear(m.front_rh_mm, m.rear_rh_mm, m.front_balance_pct,
                                                 p.front_rh_mm, p.rear_rh_mm)[0]
        if p.speed_mps is not None and req.reference_area_m2:
            q = 0.5 * req.air_density_kg_m3 * p.speed_mps ** 2 * req.reference_area_m2
            row["downforce_n"] = q * cl[0]
            row["drag_n"] = q * cd[0]
        rows.append(row)
    return {"label": f"{m.source_kind}: {m.source}", "extrapolation": "REFUSED", "model": STANDALONE_NOTE,
            "air_density_kg_m3": req.air_density_kg_m3,
            "air_density_note": "Caller-supplied or the 1.225 default (ISA sea level)",
            "points": rows,
            "lap_time_effect": "NOT_COMPUTED: run the lap solver with these coefficients to get seconds"}


class TirePoint(BaseModel):
    fz_n: float = Field(gt=0, le=50000)
    mu: float = Field(gt=0, le=4)


class TireLoadRequest(BaseModel):
    source: str = Field(min_length=3, max_length=200)
    source_kind: SourceKind
    curve: List[TirePoint] = Field(min_length=2, max_length=50)
    static_wheel_load_n: float = Field(gt=0, le=50000)
    load_transfers_n: List[float] = Field(min_length=1, max_length=50)

    @field_validator("curve")
    @classmethod
    def _sorted(cls, v):
        _increasing([p.fz_n for p in v], "curve fz_n")
        return v


def _mu(curve, fz):
    for a, b in zip(curve, curve[1:]):
        if a.fz_n <= fz <= b.fz_n:
            return a.mu + (b.mu - a.mu) * (fz - a.fz_n) / (b.fz_n - a.fz_n)
    return None


def evaluate_tire_load_sensitivity(req: TireLoadRequest) -> dict:
    out = []
    f0 = req.static_wheel_load_n
    mu0 = _mu(req.curve, f0)
    base = {"label": f"{req.source_kind}: {req.source}", "extrapolation": "REFUSED", "model": STANDALONE_NOTE}
    if mu0 is None:
        return {**base, "status": "STATIC_LOAD_OUT_OF_CURVE", "rows": []}
    for dt in req.load_transfers_n:
        row = {"load_transfer_n": dt}
        if not math.isfinite(dt) or dt < 0 or dt >= f0:
            row["status"] = "INVALID_TRANSFER"
            out.append(row)
            continue
        mi, mo = _mu(req.curve, f0 - dt), _mu(req.curve, f0 + dt)
        if mi is None or mo is None:
            row["status"] = "OUT_OF_CURVE"
            out.append(row)
            continue
        cap = mi * (f0 - dt) + mo * (f0 + dt)
        flat = 2 * mu0 * f0
        row.update(status="OK", inner_mu=mi, outer_mu=mo, axle_capacity_n=cap,
                   capacity_if_load_insensitive_n=flat, capacity_loss_pct=100 * (flat - cap) / flat)
        out.append(row)
    return {**base, "model": STANDALONE_NOTE, "status": "OK", "static_mu": mu0, "axle_note": "Two wheels at the same static load",
            "rows": out,
            "lap_time_effect": "NOT_COMPUTED: capacity loss is a grip statement, not seconds"}
