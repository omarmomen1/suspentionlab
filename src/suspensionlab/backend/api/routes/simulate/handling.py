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
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import require_permission, require_plan, UserContext
from suspensionlab.shared.models import PlanTier
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.services.engineering_question_service import EngineeringQuestionService
from suspensionlab.backend.services.simulation_service import SimulationService
from suspensionlab.backend.api.route_cache import RouteCache, cache_key
from suspensionlab.backend.api.routes.run_unit import (
    header_run_id as _header_run_id,
    open_run as _open_run,
    settle as _settle,
)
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
from suspensionlab.physics.handling_model import HandlingParams, SuspensionLUT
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


class AssumptionNotice(BaseModel):
    """One figure the route supplied on the caller's behalf, in a shape a page can render.

    The same assumptions travel twice in every response: ``assumptions_warnings`` keeps the list of
    sentences it has always returned, and ``assumption_notices`` carries them as objects.
    """

    code: str = Field(..., description="Stable identifier for the assumption, e.g. WHEEL_RATE_ASSUMED.")
    message: str = Field(..., description="The sentence this assumption contributes to assumptions_warnings.")
    assumed_value: Optional[float] = Field(
        None,
        description="The figure the route used, or null when the notice reports an input rather than an assumption.",
    )
    unit: str = Field(..., description="SI unit of assumed_value, or empty when assumed_value is null.")
    affects: List[str] = Field(..., description="The response fields this assumption moves.")
    assumed_values: Optional[Dict[str, float]] = Field(
        None, description="Every figure when the assumption covers more than one, e.g. both roll center heights."
    )


class HandlingComparisonResponse(BaseModel):
    """The Setup A vs Setup B comparison, declared so a generated client can see its shape.

    Declared from what the handler actually returns, with ``extra="allow"`` so the envelope can
    never drop a key the comparison adds.
    """

    model_config = ConfigDict(extra="allow")

    setup_a_name: str = Field(..., description="Name of the baseline setup.")
    setup_b_name: str = Field(..., description="Name of the changed setup.")
    speed_kph: float = Field(..., description="Speed the comparison was run at (km/h).")
    metrics_summary: Dict[str, Any] = Field(..., description="Both setups' scalar metrics side by side.")
    what_changed: List[Any] = Field(..., description="Parameter deltas between the two setups.")
    what_improved: List[Any] = Field(..., description="What the change bought, with the figures behind it.")
    what_got_worse: List[Any] = Field(..., description="What the change cost, with the figures behind it.")
    why: str = Field(..., description="The physical causality chain connecting the deltas to the outcome.")
    confidence: Dict[str, Any] = Field(..., description="How well supported the comparison is.")
    limitations: List[Any] = Field(..., description="What the comparison does not cover.")
    diagram_a: Dict[str, Any] = Field(..., description="The baseline handling diagram.")
    diagram_b: Dict[str, Any] = Field(..., description="The changed handling diagram.")


class HandlingSweepResponse(BaseModel):
    """The bounded parameter sweep, declared so a generated client can see its shape."""

    model_config = ConfigDict(extra="allow")

    parameter_name: str = Field(..., description="Which parameter was swept.")
    speed_kph: float = Field(..., description="Speed each point was evaluated at (km/h).")
    sweep_results: List[Dict[str, Any]] = Field(..., description="One entry per point: the value, the understeer gradient, the peak lateral acceleration and the limiting axle.")


class HandlingInvestigationResponse(BaseModel):
    """The engineering question raised from a handling finding, declared so a client can see its shape."""

    model_config = ConfigDict(extra="allow")

    question_id: UUID = Field(..., description="Identifier of the Engineering Question that was created; the column is a UUID and it serialises as a string.")
    title: str = Field(..., description="Title the question was created with.")
    status: str = Field(..., description="Creation status, e.g. CREATED.")
    message: str = Field(..., description="Human-readable confirmation naming the question.")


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


def _unsprung_assumptions(pdump: Dict[str, Any], affects: List[str]) -> List[AssumptionNotice]:
    """One notice for each unsprung mass the request did not carry."""
    notices = []
    for key, axle in (("m_uf", "front"), ("m_ur", "rear")):
        if pdump.get(key) is None:
            notices.append(
                AssumptionNotice(
                    code="UNSPRUNG_MASS_ASSUMED",
                    message=(
                        f"Unsprung mass {key} was not supplied: {UNSPRUNG_DEFAULT_KG_PER_AXLE:.1f} kg "
                        f"per {axle} axle assumed, which is both {axle} corners together."
                    ),
                    assumed_value=UNSPRUNG_DEFAULT_KG_PER_AXLE,
                    unit="kg",
                    affects=list(affects),
                )
            )
    return notices


# The handling model also carries a default Magic Formula 5.2 tyre set. It is a generic set: no measured
# tyre data sits behind it, and it is what produces the understeer gradient, the peak lateral
# acceleration and the tyre envelopes the page prints. A request that carries no tyre coefficients got
# that set and was told nothing, while the unsprung mass it did not carry was disclosed. This closes
# that gap: the response now says which set produced those figures.
TYRE_SET_ASSUMED_CODE = "TYRE_SET_ASSUMED"


def _tyre_assumptions(pdump: Dict[str, Any], affects: List[str]) -> List[AssumptionNotice]:
    """One notice when the request carried no tyre coefficients and the model's default set was used.

    ``assumed_value`` is null on purpose: the assumption is a whole coefficient set, not one figure, and
    naming a single coefficient would read as if that were the only thing that moved.
    """
    if pdump.get("tire_coeffs") is not None:
        return []
    return [
        AssumptionNotice(
            code=TYRE_SET_ASSUMED_CODE,
            message=(
                "Tyre coefficients were not supplied: the model's default Magic Formula 5.2 set was used, "
                "which is a generic set and not a measurement of this car. The understeer gradient, the "
                "peak lateral acceleration and the tyre envelopes are derived from it."
            ),
            assumed_value=None,
            unit="",
            affects=list(affects),
        )
    ]


# The handling model's wheel rates are dataclass defaults, so a request that carries neither a wheel
# rate nor a seat rate runs on these figures and the response's roll stiffness is derived from them.
# Read them off the model rather than re-typing the number, so the notice cannot drift from the car.
WHEEL_RATE_DEFAULTS_N_PER_M = {
    "K_wheel_f": float(HandlingParams.__dataclass_fields__["K_wheel_f"].default),
    "K_wheel_r": float(HandlingParams.__dataclass_fields__["K_wheel_r"].default),
}

# K_spring_f and K_spring_r are the pre-rename aliases and mean exactly what K_wheel_f and K_wheel_r
# mean, so a request that carries one has supplied that axle's rate at the wheel.
_WHEEL_RATE_ALIASES = {"K_wheel_f": "K_spring_f", "K_wheel_r": "K_spring_r"}

# Both seat rates and both motion ratios arrive together or not at all (see _build_params_obj), and
# when they arrive the model's own constructor converts them, so no wheel rate is assumed.
_SEAT_RATE_KEYS = ("spring_seat_rate_f", "spring_seat_rate_r", "MR_f", "MR_r")


def _wheel_rate_assumptions(pdump: Dict[str, Any], affects: List[str]) -> List[AssumptionNotice]:
    """One notice for each wheel rate the request did not carry and the model supplied."""
    if all(pdump.get(key) is not None for key in _SEAT_RATE_KEYS):
        return []
    notices = []
    for key, axle in (("K_wheel_f", "front"), ("K_wheel_r", "rear")):
        supplied = pdump.get(key) is not None or pdump.get(_WHEEL_RATE_ALIASES[key]) is not None
        if supplied:
            continue
        notices.append(
            AssumptionNotice(
                code="WHEEL_RATE_ASSUMED",
                message=(
                    f"Wheel rate {key} was not supplied: {WHEEL_RATE_DEFAULTS_N_PER_M[key]:.1f} N/m at the "
                    f"{axle} wheel assumed, and the understeer gradient and load transfer in this response "
                    f"are derived from it. Send K_wheel_f and K_wheel_r as rates at the wheel, or both seat "
                    f"rates with both motion ratios."
                ),
                assumed_value=WHEEL_RATE_DEFAULTS_N_PER_M[key],
                unit="N/m",
                affects=list(affects),
            )
        )
    return notices


def _assumption_notices(
    pdump: Dict[str, Any], affects: Dict[str, List[str]]
) -> List[AssumptionNotice]:
    """Every figure this route supplied on the caller's behalf, in one list."""
    return (
        _unsprung_assumptions(pdump, affects["UNSPRUNG_MASS_ASSUMED"])
        + _wheel_rate_assumptions(pdump, affects["WHEEL_RATE_ASSUMED"])
        + _tyre_assumptions(pdump, affects["TYRE_SET_ASSUMED"])
    )


def _attach_assumptions(
    payload: Dict[str, Any],
    notices: List[AssumptionNotice],
    ignored: Optional[List[AssumptionNotice]] = None,
) -> None:
    """Put the assumptions on the payload as sentences and as objects.

    `assumptions_warnings` keeps the sentences it has always carried, which are the messages of the
    assumption notices in order. `assumption_notices` carries those and, after them, one notice per
    request field that was accepted and ignored: a field the model has no parameter for moves nothing,
    so it is reported rather than described as an assumption.
    """
    payload["assumptions_warnings"] = [n.message for n in notices]
    payload["assumption_notices"] = [n.model_dump() for n in notices] + [
        n.model_dump() for n in (ignored or [])
    ]


# What each assumption moves in each response, measured by solving the page's car twice with the
# assumed figure and with a different one and diffing the payload. A field named here is one whose
# value changed; nothing else in the response did.
_DIAGRAM_AFFECTS: Dict[str, List[str]] = {
    "UNSPRUNG_MASS_ASSUMED": [
        "kus_linear_deg_per_g",
        "load_transfer_summary",
        "points",
        "tire_envelopes",
    ],
    "WHEEL_RATE_ASSUMED": ["kus_linear_deg_per_g", "load_transfer_summary", "points"],
    # Measured, not copied from the unsprung-mass list: the page's car solved with the default set and
    # with a different one (pDy1 1.05 -> 0.95, pKy1 15 -> 12) moves exactly these four fields. It does
    # not move load_transfer_summary, which is built from mass, CG height and track.
    "TYRE_SET_ASSUMED": ["ay_peak_g", "kus_linear_deg_per_g", "points", "tire_envelopes"],
    "AERO_CL_DEFAULTED": [
        "kus_linear_deg_per_g",
        "ay_peak_g",
        "load_transfer_summary",
        "points",
        "tire_envelopes",
    ],
    "ROLL_CENTER_DEFAULTED": ["roll_center_heights_m"],
}
_SCENARIO_AFFECTS: Dict[str, List[str]] = {
    "UNSPRUNG_MASS_ASSUMED": ["metrics", "time_series"],
    "WHEEL_RATE_ASSUMED": ["metrics", "time_series", "validity"],
    # Measured the same way: the step-steer scenario with the default set and with the different one
    # moves these two, and does not move validity.
    "TYRE_SET_ASSUMED": ["metrics", "time_series"],
}


# Static roll centre heights are not a handling-model parameter: the sweep reads them from the
# kinematics table (resolve_roll_center_heights, physics/handling_diagram_bounded.py) and otherwise
# falls back to 0.05 m front and 0.06 m rear. A request that carried rc_f or rc_r used to be answered
# 200 with the value discarded and the notice that would have admitted the default suppressed by the
# key's presence, so it is refused by name instead.
_ROLL_CENTER_KEYS = ("rc_f", "rc_r")


def _refuse_roll_center_inputs(pdump: Dict[str, Any]) -> None:
    """Refuse rc_f and rc_r, which this model has no parameter for and used to discard silently."""
    carried = [key for key in _ROLL_CENTER_KEYS if pdump.get(key) is not None]
    if not carried:
        return
    named = " and ".join(carried)
    verb = "is not a handling-model parameter" if len(carried) == 1 else "are not handling-model parameters"
    raise HTTPException(
        status_code=422,
        detail=(
            f"{named} {verb}, so this request is refused rather than answered. Until now the route "
            "answered 200 and discarded what it was given, and the roll centre heights the solve used "
            "were the kinematics table's or the 0.05 m front / 0.06 m rear fallback, with the notice "
            "suppressed because the key was present. Nothing internal and no page sends these fields. "
            "Static roll centre heights come from the kinematics table: send kinematics_lut_f and "
            "kinematics_lut_r (heave_z, camber, toe and rc_z arrays) or a kinematics_study_id, and drop "
            f"{named}."
        ),
    )


def _ignored_inputs(pdump: Dict[str, Any]) -> List[str]:
    """Keys the request carried that neither the model nor this route consumes."""
    known = set(HandlingParams.__dataclass_fields__) | set(_SEAT_RATE_KEYS)
    return sorted(key for key in pdump if key not in known)


def _ignored_input_notices(keys: List[str]) -> List[AssumptionNotice]:
    """One notice per key that was accepted and ignored, so the next one is visible rather than silent."""
    return [
        AssumptionNotice(
            code="IGNORED_INPUT",
            message=(
                f"Request field {key} was ignored: the handling model has no parameter for it, so the "
                f"solve ran without it."
            ),
            assumed_value=None,
            unit="",
            affects=[],
        )
        for key in keys
    ]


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
    _refuse_roll_center_inputs(pdump)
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

    # A JSON body carries a kinematics table as an object, so hand the sweep a table it can
    # evaluate. Left as a dict it reached `p.kinematics_lut_f.evaluate(0.0)`, raised
    # AttributeError inside a bare `except Exception: pass`, and the solve carried on with the
    # model's default heights while the response still looked as though the caller's table had
    # been used. Refuse an unusable table rather than defaulting behind it.
    for _key in ("kinematics_lut_f", "kinematics_lut_r"):
        _lut = p_copy.get(_key)
        if isinstance(_lut, dict):
            try:
                p_copy[_key] = SuspensionLUT(_lut)
            except Exception as exc:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"{_key} is not a usable kinematics table: {exc}. Send heave_z, camber, "
                        "toe and rc_z arrays of equal length."
                    ),
                )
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
    except HTTPException:
        raise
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

    The payload carries the assumptions twice: `assumptions_warnings` is the list of sentences it
    has always returned, and `assumption_notices` is the same list as objects (code, message,
    assumed_value, unit, affects) for a page to render.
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
        notices = _assumption_notices(req.params, _DIAGRAM_AFFECTS)
        if "C_l" not in req.params:
            notices.append(
                AssumptionNotice(
                    code="AERO_CL_DEFAULTED",
                    message=f"Aero C_l defaulted to {p.C_l:.2f} (not specified in request).",
                    assumed_value=float(p.C_l),
                    unit="1",
                    affects=list(_DIAGRAM_AFFECTS["AERO_CL_DEFAULTED"]),
                )
            )
        supplied_luts = [
            side
            for side, key in (("front", "kinematics_lut_f"), ("rear", "kinematics_lut_r"))
            if key in req.params
        ]
        if len(supplied_luts) < 2 and not req.kinematics_study_id:
            heights = diagram.get("roll_center_heights_m") or {}
            message = roll_center_notice(diagram)
            if supplied_luts:
                # One table was supplied, so only the other axle fell back: say which, rather than
                # telling a caller that sent a table that it sent none.
                missing = "rear" if supplied_luts == ["front"] else "front"
                message += (
                    f" Only the {supplied_luts[0]} table was supplied, so the {missing} height above is "
                    "the fallback."
                )
            notices.append(
                AssumptionNotice(
                    code="ROLL_CENTER_DEFAULTED",
                    message=message,
                    assumed_value=float(heights.get("front", 0.0)),
                    unit="m",
                    affects=list(_DIAGRAM_AFFECTS["ROLL_CENTER_DEFAULTED"]),
                    assumed_values={k: float(v) for k, v in heights.items()} or None,
                )
            )

        result = {
            "diagram": diagram,
            "validity": validity.to_dict(),
            "provenance": provenance,
        }
        _attach_assumptions(result, notices, _ignored_input_notices(_ignored_inputs(req.params)))
        _DIAGRAM_CACHE.record_compute()
        _DIAGRAM_CACHE.put(cache_key_diagram, result)
        response.headers["X-Cache"] = "miss"
        return await _settle(db, user, run, result, response)
    except HTTPException:
        # A refusal the caller can act on - an unusable kinematics table, an impossible mass -
        # is not a server fault, and turning it into a 500 hides what they have to fix.
        raise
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

    The payload carries the assumptions twice: `assumptions_warnings` is the list of sentences it
    has always returned, and `assumption_notices` is the same list as objects (code, message,
    assumed_value, unit, affects) for a page to render.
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
        if "assumptions_warnings" not in res:
            _attach_assumptions(
                res,
                _assumption_notices(req.params, _SCENARIO_AFFECTS),
                _ignored_input_notices(_ignored_inputs(req.params)),
            )
        _SCENARIO_CACHE.record_compute()
        _SCENARIO_CACHE.put(cache_key_scenario, res)
        response.headers["X-Cache"] = "miss"
        return await _settle(db, user, run, res, response)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Handling scenario failed: %s", exc)
        raise HTTPException(status_code=500, detail="Handling scenario simulation failed.")


@router.post("/handling/compare", response_model=HandlingComparisonResponse, dependencies=_PRO_ONLY)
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
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Handling setup comparison failed: %s", exc)
        raise HTTPException(status_code=500, detail="Setup comparison failed.")


@router.post("/handling/sweep", response_model=HandlingSweepResponse, dependencies=_PRO_ONLY)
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
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Handling parameter sweep failed: %s", exc)
        raise HTTPException(status_code=500, detail="Parameter sweep failed.")


@router.post("/handling/investigate", response_model=HandlingInvestigationResponse, dependencies=_PRO_ONLY)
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
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Investigate handling question creation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Question creation failed.")
