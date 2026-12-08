"""
backend/api/routes/simulate/handling.py
=======================================
SuspensionLab PRO — Handling Dynamics & Understeer Analysis API Routes

Endpoints:
- POST /api/v1/simulate/handling     -> Asynchronous job submission for dynamic maneuvers
- POST /api/v1/handling/diagram      -> Synchronous steady-state handling diagram (Steer vs Ay, Kus, loads)
- POST /api/v1/handling/scenario     -> Dynamic yaw scenarios (Step Steer, Ramp Steer, Constant Radius, Speed Sweep)
- POST /api/v1/handling/compare      -> Setup A vs Setup B comparison with physical causality attribution
- POST /api/v1/handling/sweep        -> Bounded parameter sensitivity studies (roll stiffness, CG height, weight dist)
- POST /api/v1/handling/investigate  -> Direct creation of traceable EngineeringQuestion / DOE experiment
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
import numpy as np
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import require_permission, require_plan, UserContext
from suspensionlab.shared.models import PlanTier
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.services.engineering_question_service import EngineeringQuestionService
from suspensionlab.backend.services.simulation_service import SimulationService
from suspensionlab.backend.api.route_cache import RouteCache, cache_key
from suspensionlab.physics.handling_analysis import (
    assess_handling_validity,
    build_handling_provenance,
    compare_handling_setups,
    simulate_yaw_response_scenario,
)
from suspensionlab.physics.handling_diagram_bounded import (
    compute_handling_diagram_bounded as compute_handling_diagram,
    roll_center_notice,
)
from suspensionlab.physics.handling_model import HandlingParams
from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.shared.models import HandlingRequest

router = APIRouter()

# Handling dynamics is a Pro feature in the UI (app/handling/page.tsx).
# The server enforces the same tier so the page and the API cannot disagree.
_PRO_ONLY = [Depends(require_plan(PlanTier.PRO))]
logger = logging.getLogger(__name__)

# The two synchronous solve routes below are pure functions of their request payload, so an
# identical payload is answered from memory instead of re-running the sweep.  Trial accounting
# stays above the cache: a hit still consumes the unit it would have consumed while computing.
_DIAGRAM_CACHE = RouteCache()
_SCENARIO_CACHE = RouteCache()
_COMPARE_CACHE = RouteCache()


class JobResponse(BaseModel):
    job_id: str
    status: str


class HandlingDiagramRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict, description="Vehicle parameters dict. m_uf and m_ur are PER AXLE (both corners together); m_s is the whole car.")
    speed_kph: float = Field(100.0, ge=10.0, le=400.0, description="Vehicle test speed (km/h)")
    max_ay_g: float = Field(1.30, ge=0.2, le=2.5, description="Maximum lateral acceleration to sweep (G)")
    setup_id: Optional[str] = Field("SETUP-001", description="Identifier of vehicle setup")
    kinematics_study_id: Optional[str] = Field(None, description="Linked kinematics study ID")


class HandlingScenarioRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict, description="Vehicle parameters dict. m_uf and m_ur are PER AXLE (both corners together); m_s is the whole car.")
    scenario_type: str = Field("step_steer", description="step_steer | ramp_steer | constant_radius | speed_sweep")
    v_kph: float = Field(100.0, ge=10.0, le=400.0, description="Initial vehicle speed (km/h)")
    steer_amplitude_deg: float = Field(3.0, ge=0.5, le=30.0, description="Steering input amplitude (deg)")
    duration_s: float = Field(6.0, ge=1.0, le=30.0, description="Simulation duration (s)")


class SetupComparisonRequest(BaseModel):
    setup_a: Dict[str, Any] = Field(..., description="Vehicle setup A parameters")
    setup_b: Dict[str, Any] = Field(..., description="Vehicle setup B parameters")
    name_a: str = Field("Setup A (Baseline)", description="Label for Setup A")
    name_b: str = Field("Setup B (Modified)", description="Label for Setup B")
    speed_kph: float = Field(100.0, ge=10.0, le=400.0, description="Evaluation speed (km/h)")


class ParameterSweepRequest(BaseModel):
    base_params: Dict[str, Any] = Field(default_factory=dict, description="Baseline vehicle parameters")
    parameter_name: str = Field("roll_dist", description="roll_dist | h_cg | K_arb_f | m")
    min_val: float = Field(0.40, description="Minimum parameter value")
    max_val: float = Field(0.70, description="Maximum parameter value")
    steps: int = Field(5, ge=3, le=10, description="Number of sweep increments")
    speed_kph: float = Field(100.0, description="Evaluation speed (km/h)")


class InvestigateHandlingRequest(BaseModel):
    title: str = Field(..., description="Title of the handling investigation question")
    finding_summary: str = Field(..., description="Observed understeer/oversteer discrepancy or limit")
    affected_regime: str = Field("Corner Entry", description="Driving regime: Entry, Mid-Corner, Exit")
    setup_a_name: str = Field("Setup A", description="Baseline setup name")
    setup_b_name: str = Field("Setup B", description="Comparison setup name")
    metrics: Dict[str, Any] = Field(default_factory=dict, description="Calculated metric deltas")
    notes: Optional[str] = Field(None, description="Optional engineering notes")
    vehicle_id: Optional[str] = Field(None, description="Vehicle ID or setup identifier")


# Unsprung mass belongs to the axles, so the route never derives it from the car's total mass. A
# request that does not carry one gets this figure PER AXLE and the response says it was assumed.
UNSPRUNG_DEFAULT_KG_PER_AXLE = 100.0


def _unsprung_assumptions(pdump: Dict[str, Any]) -> list:
    """One warning for each unsprung mass the request did not carry."""
    warnings = []
    for key, axle in (("m_uf", "front"), ("m_ur", "rear")):
        if pdump.get(key) is None:
            warnings.append(
                f"Unsprung mass {key} was not supplied: {UNSPRUNG_DEFAULT_KG_PER_AXLE:.1f} kg "
                f"per {axle} axle assumed, which is both {axle} corners together."
            )
    return warnings


def _resolve_masses(pdump: Dict[str, Any]) -> Optional[float]:
    """Put the sprung mass on the request and return the figure the caller asked for.

    HandlingParams derives a sprung mass from a total mass too, but only through a default-value test
    that also rescales all three masses by m / 1200 (physics/handling_model.py, a frozen file; the
    re-certification that removes that rescale is its own change). Naming the sprung mass here keeps
    that path unreached, so the unsprung mass the request carries is the unsprung mass the solver
    runs. A total mass and a sprung mass that do not add up are refused rather than reconciled.
    """
    unsprung = float(pdump["m_uf"]) + float(pdump["m_ur"])
    total = pdump.get("m")
    sprung = pdump.get("m_s")
    if sprung is not None:
        if total is not None and abs(float(total) - (float(sprung) + unsprung)) > 1e-6:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"mass does not add up: m {float(total):g} kg, m_s {float(sprung):g} kg, "
                    f"m_uf {float(pdump['m_uf']):g} kg and m_ur {float(pdump['m_ur']):g} kg "
                    f"per axle (both corners of each axle), so sprung plus unsprung is "
                    f"{float(sprung) + unsprung:g} kg. m must equal m_s + m_uf + m_ur: send "
                    f"m {float(sprung) + unsprung:g} kg with m_s {float(sprung):g} kg, or send m "
                    "and drop m_s so the sprung mass is the remainder."
                ),
            )
        return float(sprung)
    if total is None:
        return None
    sprung_value = float(total) - unsprung
    if sprung_value <= 0.1:
        raise HTTPException(
            status_code=422,
            detail=(
                f"a total mass of {float(total):g} kg cannot carry m_uf "
                f"{float(pdump['m_uf']):g} kg + m_ur {float(pdump['m_ur']):g} kg per axle: "
                f"{unsprung:g} kg of unsprung mass leaves no sprung mass. Send a total "
                f"above {unsprung:g} kg, or send smaller per-axle unsprung masses."
            ),
        )
    pdump["m_s"] = sprung_value
    return sprung_value


def _keep_the_split(params: HandlingParams, requested_sprung: Optional[float]) -> HandlingParams:
    """Refuse a car the model rebuilt behind the request.

    The frozen model rescales the masses when a request lands on its 1000 kg sprung-mass default with
    a total mass other than 1200 kg, which would run a different car than the one asked for. Saying so
    is better than returning numbers for a car nobody described; the re-certification that removes
    the rescale lifts this refusal.
    """
    if requested_sprung is not None and abs(params.m_s - requested_sprung) > 1e-6:
        raise HTTPException(
            status_code=422,
            detail=(
                f"this car's sprung mass ({requested_sprung:g} kg) lands on the handling model's "
                f"1000 kg default, and the model then rescales it to {params.m_s:g} kg. Send a "
                "different sprung mass, or wait for the frozen-model re-certification that removes "
                "the rescale."
            ),
        )
    return params


def _build_params_obj(pdump: Dict[str, Any]) -> HandlingParams:
    """Helper to instantiate HandlingParams safely from payload."""
    p_copy = pdump.copy()
    # Name the unsprung mass explicitly rather than letting the dataclass default stand in for it,
    # so the sprung mass is derived from a figure the response can point at.
    for _key in ("m_uf", "m_ur"):
        if p_copy.get(_key) is None:
            p_copy[_key] = UNSPRUNG_DEFAULT_KG_PER_AXLE
    requested_sprung = _resolve_masses(p_copy)
    if p_copy.get("tire_coeffs"):
        p_copy["tire_coeffs"] = TireCoeffs(**p_copy["tire_coeffs"])
    else:
        p_copy.pop("tire_coeffs", None)

    if "h_cg" in p_copy and "h_cg_s" not in p_copy:
        p_copy["h_cg_s"] = p_copy["h_cg"]

    # A rate at the spring seat is converted in exactly one place, the model's own constructor.
    # All four values are required together: a seat rate without its motion ratio is a caller
    # that has not said what it holds, and is rejected rather than guessed.
    seat_f = p_copy.pop("spring_seat_rate_f", None)
    seat_r = p_copy.pop("spring_seat_rate_r", None)
    mr_f = p_copy.pop("MR_f", None)
    mr_r = p_copy.pop("MR_r", None)
    valid_keys = HandlingParams.__dataclass_fields__.keys()
    # The aero figure belongs to physics/vehicle_aero.py. A request that does not carry
    # C_d / C_l / frontal_area runs on the preset figure rather than on the dataclass's
    # historical default, so the number the page shows is the number the run uses. The
    # dataclass keeps its own defaults: that file is frozen and certified as it stands.
    from suspensionlab.physics.vehicle_aero import aero_for_preset

    _figure = aero_for_preset(None)
    for _key, _value in (
        ("C_d", _figure.cd),
        ("C_l", _figure.cl),
        ("frontal_area", _figure.reference_area_m2),
    ):
        if p_copy.get(_key) is None:
            p_copy[_key] = _value
    if seat_f is not None or seat_r is not None:
        if None in (seat_f, seat_r, mr_f, mr_r):
            raise HTTPException(
                status_code=422,
                detail=(
                    "a spring rate at the seat needs both seat rates and both motion ratios: send "
                    "spring_seat_rate_f, spring_seat_rate_r, MR_f and MR_r together, or send "
                    "K_wheel_f and K_wheel_r as rates at the wheel"
                ),
            )
        filtered = {k: v for k, v in p_copy.items() if k in valid_keys and v is not None}
        return _keep_the_split(
            HandlingParams.from_seat_rate(seat_f, mr_f, seat_r, mr_r, **filtered), requested_sprung
        )

    # Filter recognized parameters
    filtered = {k: v for k, v in p_copy.items() if k in valid_keys and v is not None}
    return _keep_the_split(HandlingParams(**filtered), requested_sprung)


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

def _aero_block(p, supplied: dict) -> dict:
    """The aero figure this run used, and where it came from.

    physics/vehicle_aero.py owns the figure. When the request carries its own
    C_d / C_l / frontal_area those win, and the block says so rather than
    presenting the page's number as the preset's.
    """
    from suspensionlab.physics.vehicle_aero import aero_for_preset

    figure = aero_for_preset(None)
    supplied_fields = [k for k in ("C_d", "C_l", "frontal_area") if k in supplied]
    if not supplied_fields:
        return figure.as_dict()
    cda = p.C_d * p.frontal_area
    return {
        "cda_m2": round(cda, 3),
        "cla_m2": round(p.C_l * p.frontal_area, 3),
        "reference_area_m2": p.frontal_area,
        "cd": round(p.C_d, 3),
        "cl": round(p.C_l, 3),
        "provenance": "USER_INPUT",
        "reason": (
            "the request supplied " + ", ".join(supplied_fields) +
            "; nothing checked them against a published source"
        ),
        "preset_cda_m2": figure.cda_m2,
        "preset_provenance": figure.provenance.value,
        "preset_reason": figure.reason,
    }


def _header_run_id(value: Any) -> Optional[str]:
    """Read the run id a page sends back for the second and later calls of one action.

    FastAPI resolves the Header default before the handler runs; a test that calls the
    handler directly passes the default object itself, which is not a run id.
    """
    return value if isinstance(value, str) and value else None


async def _open_run(db: AsyncSession, user: Any, run_id: Any):
    """Ask whether this account may run at all, then join or open the run it is charged to.

    The access check is a read: it refuses an expired or exhausted trial before any
    work is done. The charge itself is recorded later, once the work has succeeded.
    """
    if not (user and getattr(user, "is_trial", False)):
        return None
    from suspensionlab.backend.services.trial_service import TrialService

    await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
    return await TrialService.claim_run_call(
        db, user, action="simulate", run_id=_header_run_id(run_id)
    )


async def _settle(db: AsyncSession, user: Any, run: Any, payload: Any, response: Optional[Response] = None):
    """Charge the run now that the work succeeded, and name the run in the answer.

    Nothing is charged when the computation raised, so a request that fails bills
    nothing. The run id travels in a response header, not the body: the body is the
    physics answer and stays byte-identical between two identical requests, which is
    what the route cache promises.
    """
    if run is not None or (user and getattr(user, "is_trial", False)):
        from suspensionlab.backend.services.trial_service import TrialService

        # With no run to hang the charge on (no session to record it in) the service
        # charges the call itself, which is what it did before runs existed.
        await TrialService.charge_run_once(db, user, run, action="simulate")
        if run is not None and response is not None:
            response.headers["X-Run-Id"] = str(run.id)
    return payload


@router.post("/simulate/handling", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED, dependencies=_PRO_ONLY)
async def simulate_handling(
    payload: HandlingRequest,
    user: Any = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency)
):
    """Enqueues asynchronous handling maneuver simulation."""
    try:
        job_id = await SimulationService.enqueue_simulation(
            user_id=user.user_id,
            plan=user.plan,
            job_type="SIMULATE_HANDLING",
            # exclude_unset: a field the caller did not send must not be materialised as if it
            # had been chosen. HandlingParams derives roll_dist from the car's spring + ARB roll
            # stiffness when it is absent; the schema default of 0.55 would pin an arbitrary
            # number instead and make every default request report the same front fraction.
            payload=payload.model_dump(exclude_unset=True),
            db=db,
            team_id=getattr(user, "team_id", None)
        )
        return {"job_id": job_id, "status": "PENDING"}
    except Exception as e:
        logger.exception("Unhandled error in /simulate/handling: %s", e)
        raise HTTPException(status_code=500, detail="Internal simulation error.")


@router.post("/handling/diagram", dependencies=_PRO_ONLY)
async def get_handling_diagram(
    req: HandlingDiagramRequest,
    response: Response,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
    run_id: Optional[str] = Header(default=None, alias="X-Run-Id"),
):
    """
    Computes steady-state handling diagram:
    - Steering Angle vs Lateral Acceleration (with Ackermann line)
    - Understeer Gradient Kus (deg/G)
    - Front/Rear Axle Utilization
    - Wheel Loads & Load Transfer Decomposition (Geometric, Elastic, Unsprung, Aero)
    - Pacejka MF 5.2 Tire Force Envelopes
    - Validity Report & Provenance Metadata
    """
    run = await _open_run(db, user, run_id)

    cache_key_diagram = cache_key("handling/diagram", req.model_dump())
    cached = _DIAGRAM_CACHE.get(cache_key_diagram)
    if cached is not None:
        response.headers["X-Cache"] = "hit"
        return await _settle(db, user, run, cached, response)

    try:
        p = _build_params_obj(req.params)
        diagram = compute_handling_diagram(
            p=p,
            speed_kph=req.speed_kph,
            max_ay_g=req.max_ay_g,
        )
        validity = assess_handling_validity(p)
        provenance = build_handling_provenance(
            setup_id=req.setup_id or "SETUP-001",
            kinematics_study_id=req.kinematics_study_id
        )
        fallback_warnings = _unsprung_assumptions(req.params)
        if "C_l" not in req.params:
            fallback_warnings.append(f"Aero C_l defaulted to {p.C_l:.2f} (not specified in request).")
        if "rc_f" not in req.params and "kinematics_lut_f" not in req.params and not req.kinematics_study_id:
            fallback_warnings.append(roll_center_notice(diagram))

        aero_used = _aero_block(p, req.params)
        if aero_used["provenance"] == "USER_INPUT":
            preset_cda = aero_used.get("preset_cda_m2")
            sent_cda = aero_used["cda_m2"]
            if preset_cda and abs(sent_cda - preset_cda) / preset_cda > 0.10:
                fallback_warnings.append(
                    f"Drag area {sent_cda:.2f} m2 came from this request; the compact-hatchback "
                    f"figure is {preset_cda:.2f} m2 ({aero_used['preset_provenance']})."
                )

        result = {
            "diagram": diagram,
            "validity": validity.to_dict(),
            "provenance": provenance,
            "assumptions_warnings": fallback_warnings,
            "aero": aero_used,
        }
        _DIAGRAM_CACHE.record_compute()
        _DIAGRAM_CACHE.put(cache_key_diagram, result)
        response.headers["X-Cache"] = "miss"
        return await _settle(db, user, run, result, response)
    except Exception as exc:
        logger.exception("Handling diagram generation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Handling diagram calculation failed.")


@router.post("/handling/scenario", dependencies=_PRO_ONLY)
async def run_handling_scenario(
    req: HandlingScenarioRequest,
    response: Response,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
    run_id: Optional[str] = Header(default=None, alias="X-Run-Id"),
):
    """
    Runs dynamic vehicle dynamics scenarios:
    - step_steer
    - ramp_steer
    - constant_radius
    - speed_sweep
    Returns full time-series traces, yaw rate gain, yaw time constant, sideslip, and load transfer.
    """
    run = await _open_run(db, user, run_id)

    cache_key_scenario = cache_key("handling/scenario", req.model_dump())
    cached = _SCENARIO_CACHE.get(cache_key_scenario)
    if cached is not None:
        response.headers["X-Cache"] = "hit"
        return cached

    try:
        p = _build_params_obj(req.params)
        res = simulate_yaw_response_scenario(
            p=p,
            scenario_type=req.scenario_type,
            v_kph=req.v_kph,
            steer_amplitude_deg=req.steer_amplitude_deg,
            duration_s=req.duration_s,
        )
        validity = assess_handling_validity(p, res.get("time_series"))
        res["validity"] = validity.to_dict()
        res.setdefault("assumptions_warnings", _unsprung_assumptions(req.params))
        _SCENARIO_CACHE.record_compute()
        _SCENARIO_CACHE.put(cache_key_scenario, res)
        response.headers["X-Cache"] = "miss"
        return await _settle(db, user, run, res, response)
    except Exception as exc:
        logger.exception("Handling scenario failed: %s", exc)
        raise HTTPException(status_code=500, detail="Handling scenario simulation failed.")


@router.post("/handling/compare", dependencies=_PRO_ONLY)
async def compare_setups_endpoint(
    req: SetupComparisonRequest,
    response: Response,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
    run_id: Optional[str] = Header(default=None, alias="X-Run-Id"),
):
    """
    Authoritative Setup A vs Setup B Comparison:
    - WHAT CHANGED (Parameter deltas table)
    - WHAT IMPROVED (Stability or agility gains)
    - WHAT GOT WORSE (Tradeoffs or safety margins)
    - WHY (Physical causality chain connecting roll stiffness, load transfer, tire load degressivity, and Kus)
    - CONFIDENCE & LIMITATIONS
    - Both handling diagrams and step steer responses
    """
    run = await _open_run(db, user, run_id)

    cache_key_compare = cache_key("handling/compare", req.model_dump())
    cached = _COMPARE_CACHE.get(cache_key_compare)
    if cached is not None:
        response.headers["X-Cache"] = "hit"
        return cached

    try:
        p_a = _build_params_obj(req.setup_a)
        p_b = _build_params_obj(req.setup_b)
        report = compare_handling_setups(
            setup_a=p_a,
            setup_b=p_b,
            speed_kph=req.speed_kph,
            name_a=req.name_a,
            name_b=req.name_b,
        )
        _COMPARE_CACHE.record_compute()
        _COMPARE_CACHE.put(cache_key_compare, report)
        response.headers["X-Cache"] = "miss"
        return await _settle(db, user, run, report, response)
    except Exception as exc:
        logger.exception("Handling setup comparison failed: %s", exc)
        raise HTTPException(status_code=500, detail="Setup comparison failed.")


@router.post("/handling/sweep", dependencies=_PRO_ONLY)
async def parameter_sweep_endpoint(
    req: ParameterSweepRequest,
    response: Response,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
    run_id: Optional[str] = Header(default=None, alias="X-Run-Id"),
):
    """
    Runs bounded sensitivity parameter studies (roll stiffness distribution, CG height, mass):
    Shows how Kus and peak Ay vary with setup changes.
    """
    run = await _open_run(db, user, run_id)

    try:
        p_base = _build_params_obj(req.base_params)
        vals = np.linspace(req.min_val, req.max_val, req.steps)
        sweep_results = []

        for v in vals:
            p_mod = _build_params_obj(req.base_params)
            setattr(p_mod, req.parameter_name, float(v))
            if req.parameter_name == "h_cg":
                p_mod.h_cg_s = float(v)

            diag = compute_handling_diagram(p_mod, speed_kph=req.speed_kph)
            sweep_results.append({
                "value": round(float(v), 4),
                "kus_linear_deg_per_g": diag["kus_linear_deg_per_g"],
                "ay_peak_g": diag["ay_peak_g"],
                "limiting_axle": diag["limiting_axle"],
            })

        return await _settle(db, user, run, {
            "parameter_name": req.parameter_name,
            "speed_kph": req.speed_kph,
            "sweep_results": sweep_results,
        }, response)
    except Exception as exc:
        logger.exception("Handling parameter sweep failed: %s", exc)
        raise HTTPException(status_code=500, detail="Parameter sweep failed.")


@router.post("/handling/investigate", dependencies=_PRO_ONLY)
async def investigate_handling_finding(
    req: InvestigateHandlingRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Converts a handling finding or understeer discrepancy into a formal EngineeringQuestion / DOE experiment.
    Enforces the scientific chain: MEASURED DATA -> EVENT -> EVIDENCE -> QUESTION -> EXPERIMENT.
    """
    try:
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="decision")

        question_text = (
            f"Handling analysis identified balance shift in {req.affected_regime} between {req.setup_a_name} and {req.setup_b_name}.\n"
            f"Finding: {req.finding_summary}\n"
            f"Key metrics: {req.metrics}\n"
            f"What setup adjustments (anti-roll bars, spring rates, or ride heights) are recommended to achieve the target vehicle balance?"
        )
        if req.notes:
            question_text += f"\nEngineer notes: {req.notes}"

        context = {
            "source": "HANDLING_ANALYSIS",
            "setup_a": req.setup_a_name,
            "setup_b": req.setup_b_name,
            "affected_regime": req.affected_regime,
            "metrics": req.metrics,
        }

        created = await EngineeringQuestionService.create_question(
            db=db,
            user_id=user.user_id,
            user_name=user.name or user.email,
            title=req.title,
            question_text=question_text,
            vehicle_id=req.vehicle_id or "Formula 1 2026 Spec (CAR 07)",
            setup_id=req.setup_b_name,
            severity="MEDIUM",
            source="HANDLING_ANALYSIS",
            context_data=context,
        )

        return {
            "question_id": created.id,
            "title": created.title,
            "status": "CREATED",
            "message": f"Successfully created Engineering Question #{created.id} from Handling Analysis.",
        }
    except Exception as exc:
        logger.exception("Investigate handling question creation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Question creation failed.")
