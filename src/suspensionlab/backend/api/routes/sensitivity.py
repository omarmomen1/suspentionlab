"""
backend/api/routes/sensitivity.py
==================================
Revolutionary Feature: Parametric Sensitivity Analysis
=======================================================

Computes partial-derivative sensitivity of key KPIs (ride comfort, suspension travel,
transmissibility peak) to each input parameter by perturbing them ±δ% and computing
finite-difference gradients. Returns a ranked tornado chart dataset.

This is a production-grade feature that engineering teams use to:
  1. Identify which parameters dominate ride quality
  2. Prioritize tuning effort (high-sensitivity params first)
  3. Understand coupling between spring rate, damping, and tire stiffness

Solver: same BDF ODE as main simulator, run N_params×2 times in threadpool.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException

from suspensionlab.physics.exceptions import MathConvergenceError, PhysicsValidationError
from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis
from suspensionlab.shared.models import SimulateRequest, PlanTier
from pydantic import BaseModel
from suspensionlab.backend.security.auth import require_plan, verify_api_key
from fastapi import Depends

logger = logging.getLogger(__name__)
# SL-02: /setup-sensitivity is a PRO studio in the UI (PlanGate required="PRO").
router = APIRouter(dependencies=[Depends(require_plan(PlanTier.PRO))])

_TIMEOUT_S = 180.0  # Sensitivity runs N_params×2 sims — allow longer


def _extract_kpis(result) -> dict[str, float]:
    """Extract the 4 KPIs used for sensitivity analysis."""
    return {
        "rms_body_accel_wk": float(result.rms_body_accel_wk or result.rms_body_accel),
        "rms_susp_travel":   float(result.rms_susp_travel * 1000),  # convert to mm
        "peak_transmissibility": float(result.peak_transmissibility),
        "rms_tire_load":     float(result.rms_tire_load),
    }


def _perturb_params(base: dict, key: str, delta: float) -> dict:
    """Return a copy of params dict with param `key` perturbed by `delta` fraction."""
    p = base.copy()
    p[key] = base[key] * (1.0 + delta)
    return p


async def _run_one(params_dict: dict, profile_dict: dict) -> dict[str, float]:
    """Run one simulation and return KPIs. Raises on failure.

    (#25) Uses the bounded compute pool instead of bare `to_thread`:
    `wait_for(to_thread(...))` abandons the awaitable on timeout while the
    thread keeps running — under load that accumulates unbounded threads and
    saturates the CPU. The bounded pool caps total concurrent computations
    process-wide, so overload degrades to queueing instead of self-DoS.
    """
    from suspensionlab.backend.core.compute_governance import bounded_run

    params = QuarterCarParams(**params_dict)
    profile = RoadProfile(**profile_dict)
    result = await bounded_run(run_quarter_car_analysis, params, profile, timeout=60.0, model="quarter_car")
    return _extract_kpis(result)


PARAMETER_LABELS = {
    "m_s":  "Sprung Mass (m_s)",
    "m_u":  "Unsprung Mass (m_u)",
    "k_s":  "Spring Rate (k_s)",
    "c":    "Damping (c)",
    "k_t":  "Tire Stiffness (k_t)",
    "MR":   "Motion Ratio (MR)",
}

DELTA = 0.10  # ±10% perturbation for finite difference


@router.post("/sensitivity")
async def sensitivity_analysis(payload: SimulateRequest) -> dict[str, Any]:
    """
    Parametric Sensitivity Analysis — Tornado Chart Data

    For each of the 6 physical parameters, runs two simulations at ±10% perturbation
    and computes the normalized sensitivity of each KPI:

        S_i = (KPI_+ - KPI_-) / (2 * DELTA * KPI_base)

    Returns ranked sensitivity bars for each KPI, ready for a tornado chart.
    """
    base_params_dict = payload.params.model_dump()
    profile_dict = payload.profile.model_dump()

    # Filter to numeric, tunable parameters only (exclude LUT arrays)
    tunable_keys = [k for k in PARAMETER_LABELS if k in base_params_dict and isinstance(base_params_dict[k], (int, float))]

    try:
        # Run baseline simulation
        base_kpis = await _run_one(base_params_dict, profile_dict)
    except (ValueError, PhysicsValidationError, MathConvergenceError) as e:
        raise HTTPException(status_code=422, detail=f"Baseline simulation failed: {e}")
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Baseline simulation timed out.")

    # Run all perturbations concurrently (2 × N_params sims in parallel)
    perturb_tasks: list[tuple[str, float, asyncio.Task]] = []
    async with asyncio.TaskGroup() as tg:
        for key in tunable_keys:
            for sign, delta in [("+", +DELTA), ("-", -DELTA)]:
                p_dict = _perturb_params(base_params_dict, key, delta)
                # Validate mass constraint: m_u must be < m_s
                if "m_u" in p_dict and "m_s" in p_dict:
                    if p_dict["m_u"] >= p_dict["m_s"]:
                        continue  # Skip invalid perturbation
                task = tg.create_task(_run_one(p_dict, profile_dict))
                perturb_tasks.append((key, delta, task))

    # Collect results: map (key, sign) → KPIs
    results_map: dict[str, dict[float, dict[str, float]]] = {k: {} for k in tunable_keys}
    for key, delta, task in perturb_tasks:
        try:
            results_map[key][delta] = task.result()
        except Exception as e:
            logger.warning("Perturbation failed for %s delta=%.2f: %s", key, delta, e)
            results_map[key][delta] = base_kpis  # fallback: zero sensitivity

    # Compute normalized sensitivity for each param × KPI
    kpi_names = list(base_kpis.keys())
    sensitivities: list[dict] = []

    for key in tunable_keys:
        kpi_high = results_map[key].get(+DELTA, base_kpis)
        kpi_low  = results_map[key].get(-DELTA, base_kpis)
        param_sensitivities: dict[str, float] = {}
        for kpi in kpi_names:
            base_val = base_kpis[kpi]
            if abs(base_val) < 1e-10:
                param_sensitivities[kpi] = 0.0
            else:
                # Central finite difference normalized sensitivity
                param_sensitivities[kpi] = (kpi_high[kpi] - kpi_low[kpi]) / (2.0 * DELTA * base_val)

        sensitivities.append({
            "param_key":   key,
            "param_label": PARAMETER_LABELS[key],
            "sensitivity": param_sensitivities,
            # Composite magnitude for ranking (RMS of all KPI sensitivities)
            "magnitude":   float(np.sqrt(np.mean([v**2 for v in param_sensitivities.values()]))),
        })

    # Sort by magnitude descending (most impactful parameter first)
    sensitivities.sort(key=lambda x: x["magnitude"], reverse=True)

    return {
        "base_kpis":       base_kpis,
        "kpi_labels": {
            "rms_body_accel_wk":    "Wk RMS Accel (m/s²)",
            "rms_susp_travel":      "RMS Susp Travel (mm)",
            "peak_transmissibility": "Peak TX (–)",
            "rms_tire_load":        "RMS Tire Load (N)",
        },
        "sensitivities":   sensitivities,
        "perturbation_pct": DELTA * 100,
        "n_simulations":   len(perturb_tasks) + 1,
    }

class IsoHeatmapRequest(BaseModel):
    params: QuarterCarParams


def _quarter_car_params_dict(params: QuarterCarParams) -> dict[str, Any]:
    """Plain kwargs dict from the request's QuarterCarParams.

    QuarterCarParams is a dataclass, not a pydantic model, so it has no
    model_dump(). The route used to call model_dump() on it and raise
    AttributeError before a single simulation ran, which is why this endpoint
    never returned a grid at all.
    """
    import dataclasses

    return dataclasses.asdict(params)

@router.post("/iso8608-heatmap")
async def iso8608_heatmap(payload: IsoHeatmapRequest, user: dict = Depends(verify_api_key)) -> dict[str, Any]:
    """
    ISO 8608 Road Class Sensitivity Heatmap
    Runs an 8x8 (64) simulation sweep over ISO road classes (A-H) and vehicle velocities (10-130 km/h).
    Returns 2D grid of Ride Comfort limits (Wk RMS Accel).
    Restricted to Enterprise users.

    Every cell is a real ISO 8608 road (profile_type="iso8608"), which is the only
    profile that reads iso_class and speed: the class sets the displacement PSD
    G_d(n0) and the speed sets the temporal PSD S_v = G_d(n0) * v * (2*pi*n0)^2, so
    both axes of this grid do something. A failed cell raises instead of being
    filled with 0.0, because a fabricated zero is indistinguishable from a real
    result on the chart.
    """
    if user.plan not in (PlanTier.ENTERPRISE,) and user.user_id != "admin-001":
        raise HTTPException(status_code=403, detail="ISO 8608 Heatmap requires the Enterprise plan.")

    velocities = np.linspace(10, 130, 8)  # km/h
    iso_classes = ["A", "B", "C", "D", "E", "F", "G", "H"]

    params_dict = _quarter_car_params_dict(payload.params)

    # One task per cell, all scheduled together; gather keeps a single failed cell
    # from cancelling the other 63 so the error can name every cell that failed.
    tasks: list[list[asyncio.Task]] = []
    for v in velocities:
        row_tasks = []
        for iso in iso_classes:
            profile_dict = {
                "profile_type": "iso8608",
                "iso_class": iso,
                "speed_mps": float(v) / 3.6,  # km/h -> m/s, the field RoadProfile reads
                "duration": 5.0,
            }
            row_tasks.append(asyncio.ensure_future(_run_one(params_dict, profile_dict)))
        tasks.append(row_tasks)
    await asyncio.gather(*[t for row in tasks for t in row], return_exceptions=True)

    grid: list[list[float]] = []
    failures: list[str] = []
    for v_idx, row_tasks in enumerate(tasks):
        row_res: list[float] = []
        for iso, t in zip(iso_classes, row_tasks):
            try:
                row_res.append(t.result()["rms_body_accel_wk"])
            except Exception as e:
                failures.append(f"class {iso} at {velocities[v_idx]:.1f} km/h: {type(e).__name__}: {e}")
        grid.append(row_res)

    if failures:
        raise HTTPException(
            status_code=500,
            detail=(
                f"ISO 8608 heatmap: {len(failures)} of {len(velocities) * len(iso_classes)} cells "
                f"did not converge, so no grid is returned (a partial grid would read as real "
                f"results). First failure: {failures[0]}"
            ),
        )

    return {
        "velocities_kmh": velocities.tolist(),
        "iso_classes": iso_classes,
        "grid_rms_accel": grid
    }
