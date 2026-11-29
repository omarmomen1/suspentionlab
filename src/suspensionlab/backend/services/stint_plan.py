"""Wave 24: stint and fuel curve from caller-supplied rates. No rate is invented.

lap_n = base_lap_s + fuel_s_per_kg * fuel_remaining_kg + deg_s_per_lap * laps_on_tire
(linear in each term, as the caller states them). Fastest race and fastest lap differ
because fuel burns off while tires wear. One-stop optimum is found by exhaustive search.
"""
from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, Field, model_validator

SourceKind = Literal["LOGGED", "MEASURED", "PUBLISHED", "USER_SUPPLIED", "SPEC_HYPOTHESIS"]


class Compound(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    deg_s_per_lap: float = Field(ge=0, le=10)
    deg_s_per_lap_low: float | None = Field(default=None, ge=0, le=10)
    deg_s_per_lap_high: float | None = Field(default=None, ge=0, le=10)
    source: str = Field(min_length=3, max_length=200)
    source_kind: SourceKind


class StintRequest(BaseModel):
    laps: int = Field(ge=2, le=200)
    base_lap_s: float = Field(gt=20, le=600)
    start_fuel_kg: float = Field(ge=0, le=300)
    burn_kg_per_lap: float = Field(ge=0, le=20)
    fuel_s_per_kg: float = Field(ge=0, le=1)
    fuel_source: str = Field(min_length=3, max_length=200)
    fuel_source_kind: SourceKind
    pit_loss_s: float = Field(ge=0, le=120)
    compounds: List[Compound] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def _fuel_enough(self):
        if self.burn_kg_per_lap * self.laps > self.start_fuel_kg + 1e-9:
            raise ValueError("start_fuel_kg does not cover laps x burn_kg_per_lap")
        return self


def _stint_time(req, first, last, deg, tire_age0=0):
    t = 0.0
    for lap in range(first, last + 1):
        fuel = req.start_fuel_kg - req.burn_kg_per_lap * (lap - 1)
        t += req.base_lap_s + req.fuel_s_per_kg * fuel + deg * (lap - first + tire_age0)
    return t


def build_stint_plan(req: StintRequest) -> dict:
    n = req.laps
    curves = []
    for c in req.compounds:
        laps = []
        for lap in range(1, n + 1):
            fuel = req.start_fuel_kg - req.burn_kg_per_lap * (lap - 1)
            row = {"lap": lap, "fuel_kg": fuel,
                   "lap_s": req.base_lap_s + req.fuel_s_per_kg * fuel + c.deg_s_per_lap * (lap - 1)}
            if c.deg_s_per_lap_low is not None and c.deg_s_per_lap_high is not None:
                row["lap_s_low"] = req.base_lap_s + req.fuel_s_per_kg * fuel + c.deg_s_per_lap_low * (lap - 1)
                row["lap_s_high"] = req.base_lap_s + req.fuel_s_per_kg * fuel + c.deg_s_per_lap_high * (lap - 1)
            laps.append(row)
        curves.append({"compound": c.name, "label": f"{c.source_kind}: {c.source}",
                       "no_stop_total_s": sum(r["lap_s"] for r in laps),
                       "fastest_lap_s": min(r["lap_s"] for r in laps), "laps": laps})
    best = None
    for a in req.compounds:
        for b in req.compounds:
            for stop in range(1, n):
                tot = (_stint_time(req, 1, stop, a.deg_s_per_lap) + req.pit_loss_s
                       + _stint_time(req, stop + 1, n, b.deg_s_per_lap))
                if best is None or tot < best["total_s"]:
                    best = {"stop_after_lap": stop, "first_compound": a.name, "second_compound": b.name, "total_s": tot}
    no_stop = min(curves, key=lambda c: c["no_stop_total_s"])
    best["gain_vs_best_no_stop_s"] = no_stop["no_stop_total_s"] - best["total_s"]
    best["stops_worth_it"] = best["gain_vs_best_no_stop_s"] > 0
    return {"curves": curves,
            "best_no_stop": {"compound": no_stop["compound"], "total_s": no_stop["no_stop_total_s"]},
            "best_one_stop": best,
            "fuel_label": f"{req.fuel_source_kind}: {req.fuel_source}",
            "note": "Computed only from the supplied rates. Fastest lap and fastest race are different objectives here."}
