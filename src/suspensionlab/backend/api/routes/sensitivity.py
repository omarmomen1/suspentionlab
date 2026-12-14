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
import uuid
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.physics.exceptions import MathConvergenceError, PhysicsValidationError
from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis
from suspensionlab.shared.models import SimulateRequest, PlanTier
from pydantic import BaseModel
from suspensionlab.backend.api.routes.run_unit import RUN_ID_HEADER, open_run, settle
from suspensionlab.backend.api.routes.solver_gate import solver_gate_admission_only
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import require_plan, verify_api_key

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

# Wall-clock budgets, chosen so a request finishes inside the studio proxy cut (~30 s).
# The compute pool defaults to ONE worker (compute_governance._pool_size), so the 12
# perturbations at the per-call 60 s timeout could otherwise hold this request open for up to
# 12 minutes, and the 64-cell heatmap for up to 64 minutes. A cell or parameter that has not
# finished by its deadline is reported as not computed, exactly like a solver exception.
BASELINE_DEADLINE_S = 12.0
PERTURBATION_DEADLINE_S = 15.0
HEATMAP_DEADLINE_S = 20.0


def _build_sensitivities(
    base_kpis: dict[str, float],
    tunable_keys: list[str],
    results_map: dict[str, dict[float, dict[str, float]]],
    unavailable: dict[tuple[str, float], str],
) -> list[dict]:
    """Normalized sensitivity per parameter and KPI, from the sides that actually ran.

    The central difference is (kpi(+d) - kpi(-d)) / (2 d base). When only one side could be
    formed, the one-sided difference is divided by ONE d, not two: using the central
    denominator with a stale value in place of the missing side returns exactly half the true
    derivative, which is a plausible-looking wrong number rather than a visible failure.

    A parameter where neither side ran gets ``None`` for every KPI, ``magnitude`` None and a
    status naming the reason. It is never filled with ``0.0``: a zero bar states that the
    parameter does not move the KPI, which is a result, and the tornado chart draws it as one.
    """
    kpi_names = list(base_kpis.keys())
    sensitivities: list[dict] = []

    for key in tunable_keys:
        high = results_map[key].get(+DELTA)
        low = results_map[key].get(-DELTA)
        missing = [d for d in (+DELTA, -DELTA) if d not in results_map[key]]

        if high is None and low is None:
            sensitivities.append({
                "param_key":   key,
                "param_label": PARAMETER_LABELS[key],
                "sensitivity": {kpi: None for kpi in kpi_names},
                "magnitude":   None,
                "status":      unavailable.get((key, missing[0]), "PERTURBATION_NOT_RUN"),
                "unavailable_deltas_pct": [d * 100.0 for d in missing],
            })
            continue

        if high is not None and low is not None:
            status = "COMPUTED_CENTRAL"
        elif high is not None:
            status = "COMPUTED_FORWARD"
        else:
            status = "COMPUTED_BACKWARD"

        param_sensitivities: dict[str, Any] = {}
        for kpi in kpi_names:
            base_val = base_kpis[kpi]
            if abs(base_val) < 1e-10:
                param_sensitivities[kpi] = 0.0
            elif status == "COMPUTED_CENTRAL":
                param_sensitivities[kpi] = (high[kpi] - low[kpi]) / (2.0 * DELTA * base_val)
            elif status == "COMPUTED_FORWARD":
                param_sensitivities[kpi] = (high[kpi] - base_val) / (DELTA * base_val)
            else:
                param_sensitivities[kpi] = (base_val - low[kpi]) / (DELTA * base_val)

        row = {
            "param_key":   key,
            "param_label": PARAMETER_LABELS[key],
            "sensitivity": param_sensitivities,
            # Composite magnitude for ranking (RMS of all KPI sensitivities)
            "magnitude":   float(np.sqrt(np.mean([v**2 for v in param_sensitivities.values()]))),
            "status":      status,
        }
        if missing:
            row["unavailable_deltas_pct"] = [d * 100.0 for d in missing]
        sensitivities.append(row)

    # Sort by magnitude descending (most impactful parameter first); parameters with no
    # computed sensitivity are listed last rather than ranked as zero impact.
    sensitivities.sort(key=lambda x: (x["magnitude"] is None, -(x["magnitude"] or 0.0)))
    return sensitivities


class TornadoSolveFailed(Exception):
    """The sweep could not produce an answer, with the status the API should answer."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.status_code = status_code


async def run_tornado_solve(payload: SimulateRequest) -> dict[str, Any]:
    """
    Parametric Sensitivity Analysis — Tornado Chart Data

    For each of the 6 physical parameters, runs two simulations at ±10% perturbation
    and computes the normalized sensitivity of each KPI:

        S_i = (KPI_+ - KPI_-) / (2 * DELTA * KPI_base)

    Returns ranked sensitivity bars for each KPI, ready for a tornado chart.

    This is the solve with no transport in it: the inline path and the background run
    opened by POST /sensitivity both call it, so the two cannot drift apart.
    """
    base_params_dict = payload.params.model_dump()
    profile_dict = payload.profile.model_dump()

    # Filter to numeric, tunable parameters only (exclude LUT arrays)
    tunable_keys = [k for k in PARAMETER_LABELS if k in base_params_dict and isinstance(base_params_dict[k], (int, float))]

    try:
        # Run baseline simulation. Bounded as well: with a pool of one worker a hung solve
        # would hold the request past the proxy cut, and the user would get nothing at all
        # instead of a labelled timeout.
        base_kpis = await asyncio.wait_for(
            _run_one(base_params_dict, profile_dict), BASELINE_DEADLINE_S
        )
    except (ValueError, PhysicsValidationError, MathConvergenceError) as e:
        raise TornadoSolveFailed(f"Baseline simulation failed: {e}", status_code=422)
    except asyncio.TimeoutError:
        raise TornadoSolveFailed("Baseline simulation timed out.", status_code=504)

    # Run all perturbations concurrently. One perturbed run that fails or cannot be formed
    # must not erase the rest of the chart, and it must not be reported as a zero
    # sensitivity either: a zero bar says "this parameter does not move this KPI", which is
    # a result. Anything that did not run is reported as not computed, with the reason.
    jobs: list[tuple[str, float]] = []
    unavailable: dict[tuple[str, float], str] = {}
    pending: list[asyncio.Task] = []
    for key in tunable_keys:
        for delta in (+DELTA, -DELTA):
            p_dict = _perturb_params(base_params_dict, key, delta)
            # Validate mass constraint: m_u must be < m_s
            if "m_u" in p_dict and "m_s" in p_dict and p_dict["m_u"] >= p_dict["m_s"]:
                unavailable[(key, delta)] = "PERTURBATION_INVALID_UNSPRUNG_EXCEEDS_SPRUNG"
                continue
            jobs.append((key, delta))
            pending.append(asyncio.create_task(_run_one(p_dict, profile_dict)))

    done, still_running = await asyncio.wait(pending, timeout=PERTURBATION_DEADLINE_S)
    for task in still_running:
        task.cancel()

    # Collect results: map (key, delta) → KPIs
    results_map: dict[str, dict[float, dict[str, float]]] = {k: {} for k in tunable_keys}
    for (key, delta), task in zip(jobs, pending):
        if task in still_running or task.cancelled():
            logger.warning("Perturbation deadline exceeded for %s delta=%+.2f", key, delta)
            unavailable[(key, delta)] = "PERTURBATION_DEADLINE_EXCEEDED"
            continue
        exc = task.exception()
        if exc is not None:
            logger.warning("Perturbation failed for %s delta=%+.2f: %s", key, delta, exc)
            unavailable[(key, delta)] = "PERTURBATION_SOLVER_FAILED"
        else:
            results_map[key][delta] = task.result()

    sensitivities = _build_sensitivities(base_kpis, tunable_keys, results_map, unavailable)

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
        "n_simulations":   len(jobs) + 1,
        "n_perturbations_not_computed": len(unavailable),
    }


class TornadoRequest(SimulateRequest):
    """The solve request plus the one transport switch this route has.

    ``async_run`` defaults to true: the sweep is submitted, answered 202, and polled
    with the run id that answer carries. ``false`` keeps the old single-response
    behaviour for callers that cannot poll (the SDK, a script), and accepts the risk
    that anything in front of the API may cut a request held open that long.
    """

    async_run: bool = True


#: The tornado is submit-then-poll, so it has its own include: admission here, and the
#: trial run is billed by the poll that hands the answer over (services/tornado_runs.py),
#: never by the request that merely started the work.
tornado_router = APIRouter(dependencies=[Depends(require_plan(PlanTier.PRO))])

#: Reading a stored answer runs no solver and spends nothing, so the poll carries no
#: solver gate: a trial that expires between submit and poll still receives the answer
#: it is about to be charged for.
tornado_poll_router = APIRouter(dependencies=[Depends(require_plan(PlanTier.PRO))])


@tornado_router.post("/sensitivity")
async def sensitivity_analysis(
    payload: TornadoRequest,
    response: Response,
    x_run_id: str | None = Header(default=None, alias=RUN_ID_HEADER),
    user: Any = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
    _admission: Any = Depends(solver_gate_admission_only),
) -> Any:
    """Run the tornado: submit it and poll, or run it inline when asked to.

    A sweep is thirteen quarter-car solves, measured at 23.7 s in production, and any
    proxy in front of this API can cut a request held open that long: the studio's own
    rewrite hop gives up at 30 s and answers 500 text/plain. So the default answer is
    202 with a run id the client keeps and polls. Present that id again and the same
    run answers, whether it is still solving or already finished, so the retry that
    follows a dropped connection never opens or pays for a second run.
    """
    run_id = None
    if x_run_id:
        try:
            run_id = uuid.UUID(str(x_run_id))
        except (ValueError, AttributeError, TypeError):
            raise HTTPException(status_code=400, detail="This run id is not one this account opened.")

    if payload.async_run is False:
        # The old single-response path, kept for callers that cannot poll. Same billing
        # rule as the polled path: one trial run, recorded only after the solve produced
        # an answer, and committed before the response leaves.
        run = await open_run(db, user, x_run_id)
        try:
            result = await run_tornado_solve(payload)
        except TornadoSolveFailed as failed:
            raise HTTPException(status_code=failed.status_code, detail=str(failed))
        return await settle(db, user, run, result, response)

    from suspensionlab.backend.services import tornado_runs
    from suspensionlab.backend.services.compute_governance import PLAN_QUOTAS

    plan = str(getattr(user, "plan", None) or "free").lower()
    quota = PLAN_QUOTAS.get(plan, PLAN_QUOTAS["free"]).max_concurrent_jobs
    try:
        job = await tornado_runs.submit(
            db,
            user=user,
            request_data=payload.model_dump(exclude={"async_run"}),
            solver=_solve_from_stored_params,
            run_id=run_id,
            max_concurrent=quota,
        )
    except tornado_runs.RunIdNotMine:
        raise HTTPException(status_code=400, detail="This run id is not one this account opened.")
    except tornado_runs.TornadoRunBusy as busy:
        raise HTTPException(
            status_code=429,
            detail={
                "message": str(busy),
                "run_id": busy.active_run_id,
                "poll": f"/api/v1/sensitivity/runs/{busy.active_run_id}",
            },
        )

    view = tornado_runs.public_status(job)
    return JSONResponse(
        status_code=202,
        content={
            "run_id": str(job.id),
            "status": view["status"],
            "poll": f"/api/v1/sensitivity/runs/{job.id}",
        },
        headers={RUN_ID_HEADER: str(job.id)},
    )


async def _solve_from_stored_params(request_data: dict[str, Any]) -> dict[str, Any]:
    """The solve a background run executes, rebuilt from the row's stored inputs."""
    return await run_tornado_solve(SimulateRequest(**request_data))


@tornado_poll_router.get("/sensitivity/runs/{run_id}")
async def get_tornado_run(
    run_id: str,
    user: Any = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
) -> dict[str, Any]:
    """Poll one submitted sweep.

    Answers queued, running, the finished chart, or the failure with the solver's own
    words. A run whose heartbeat stopped is reported failed with that reason rather
    than as running forever. The poll that first returns a finished chart records the
    trial run, once; every later poll returns the same chart and charges nothing.
    """
    from suspensionlab.backend.services import tornado_runs

    try:
        rid = uuid.UUID(run_id)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(status_code=404, detail="No such run.")
    view = await tornado_runs.read_status(db, user=user, run_id=rid)
    if view is None:
        raise HTTPException(status_code=404, detail="No such run.")
    return view


class IsoHeatmapRequest(BaseModel):
    params: QuarterCarParams

@router.post("/iso8608-heatmap")
async def iso8608_heatmap(payload: IsoHeatmapRequest, user: dict = Depends(verify_api_key)) -> dict[str, Any]:
    """
    ISO 8608 Road Class Sensitivity Heatmap
    Runs an 8x8 (64) simulation sweep over ISO road classes (A-H) and vehicle velocities (10-130 km/h).
    Returns 2D grid of Ride Comfort limits (Wk RMS Accel).
    Restricted to Enterprise users.
    """
    if user.plan not in (PlanTier.ENTERPRISE,) and user.user_id != "admin-001":
        raise HTTPException(status_code=403, detail="ISO 8608 Heatmap requires the Enterprise plan.")

    velocities = np.linspace(10, 130, 8)  # km/h
    iso_classes = ["A", "B", "C", "D", "E", "F", "G", "H"]
    
    # A cell whose simulation failed is reported as not computed with its own status.
    # It used to be appended as 0.0, which reads as a 0 m/s² ride-comfort result on the
    # Enterprise grid.
    jobs: list[tuple[int, int, asyncio.Task]] = []
    for v_idx, v in enumerate(velocities):
        for c_idx, iso in enumerate(iso_classes):
            # profile kwargs
            profile_dict = {
                "profile_type": "random",
                "iso_class": iso,
                "velocity": v / 3.6,  # m/s
                "duration": 5.0,  # fast sweep
            }
            jobs.append((v_idx, c_idx, asyncio.create_task(_run_one(payload.params.model_dump(), profile_dict))))

    done, still_running = await asyncio.wait(
        [t for _, _, t in jobs], timeout=HEATMAP_DEADLINE_S
    )
    for task in still_running:
        task.cancel()

    grid: list[list[Any]] = [[None] * len(iso_classes) for _ in velocities]
    status_grid: list[list[str]] = [["NOT_RUN"] * len(iso_classes) for _ in velocities]
    n_not_computed = 0

    for v_idx, c_idx, task in jobs:
        if task in still_running or task.cancelled():
            status_grid[v_idx][c_idx] = "DEADLINE_EXCEEDED"
            n_not_computed += 1
            continue
        outcome = task.exception()
        if outcome is not None:
            logger.warning(
                "Heatmap sim failed for ISO %s at %.0f km/h: %s",
                iso_classes[c_idx], velocities[v_idx], outcome,
            )
            status_grid[v_idx][c_idx] = "SIM_FAILED"
            n_not_computed += 1
            continue
        value = task.result().get("rms_body_accel_wk")
        if value is None:
            status_grid[v_idx][c_idx] = "KPI_MISSING"
            n_not_computed += 1
            continue
        grid[v_idx][c_idx] = value
        status_grid[v_idx][c_idx] = "COMPUTED"

    return {
        "velocities_kmh": velocities.tolist(),
        "iso_classes": iso_classes,
        "grid_rms_accel": grid,
        "status_grid": status_grid,
        "cells_total": len(jobs),
        "cells_not_computed": n_not_computed,
    }
