"""
backend/api/routes/lap_sim_routes.py
=====================================
SuspensionLab PRO — Lap Simulator API Routes

Endpoints
---------
POST /lapsim/run         Run a QSS lap simulation from GPS arrays
POST /lapsim/upload_gpx  Parse a GPX file → lat/lon/elev arrays
GET  /lapsim/ggv         Pre-compute and return the GGV envelope for a vehicle
"""

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
import uuid
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator
import defusedxml.ElementTree as ET
import gpxpy
import logging
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from suspensionlab.backend.api.routes.solver_gate import solver_gate

#: The two refusals a quota-gated solver route can answer, declared so a client can tell them
#: apart. They need opposite handling: 402 is terminal until the plan is upgraded or credits are
#: bought, while 429 is the per-account inline concurrency cap - another run of this account's is
#: still in flight - and is transient, safe to retry once that one finishes. It is not a
#: rate-limit window and retrying it immediately will not succeed.
_QUOTA_RESPONSES = {
    402: {
        "description": (
            "Monthly simulation quota reached. Terminal until the plan is upgraded or simulation "
            "credits are bought; the body names the count and the cap."
        )
    },
    429: {
        "description": (
            "Per-account inline concurrency cap: another run from this account is still in "
            "flight. Transient - retry once it finishes. Not a rate-limit window."
        )
    },
    403: {
        "description": (
            "The account behind the request could not be identified, so the concurrency lease "
            "could not be taken and no run was started. Nothing was charged. Permanent for this "
            "principal, not a retryable condition."
        )
    },
}
from suspensionlab.backend.core.compute_governance import (
    record_simulation_usage,
    simulation_quota_admission,
)
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import require_plan, verify_api_key, UserContext
from suspensionlab.backend.core.compute_timeout import run_with_timeout
from suspensionlab.shared.models import PlanTier
from suspensionlab.backend.security.rate_limit import RateLimiter
from suspensionlab.physics.lap_sim import (
    LapSimVehicle, MassProperties, AeroMap, PowertrainModel,
    parse_track_from_gps, parse_track_from_curvature, solve_lap, TrackSegment,
    FAST_QUASI_STEADY,
    simulate_lap, compute_ggv_surface, get_builtin_track,
    parse_segments_array, parse_telemetry_csv, VehicleParameters,
)
from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicVehicleParams,
    DynamicTrackModel,
    solve_dynamic_lap,
    DYNAMIC_TRANSIENT_14DOF,
    FAST_QSS,
    TRANSIENT_ENGINEERING,
    HIGH_FIDELITY_LAP,
    DifferentialType,
    DifferentialConfig,
    solve_transient_maneuver,
    compare_quasi_steady_vs_dynamic,
    cross_validate_qss_and_transient,
)
from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.physics.suspension_aero_coupling import (
    SuspensionConfig,
    CoupledVehicleModel,
)

# SL-02: /lap-sim is a PRO studio in the UI (PlanGate required="PRO").
router = APIRouter(tags=["Lap Simulation"], dependencies=[Depends(require_plan(PlanTier.PRO))])

MAX_GPS_POINTS = 10_000

# ── Tire calibration for the dynamic (14-DOF) path ─────────────────────────────
# One place where the product decides which tire stiffness it simulates. The base is the
# codebase nominal pKy1 = 15.0 (TireCoeffs default; PKY1 = -15.0 in the canonical .tir),
# recorded on the calibration record so a multiplier cannot drift between bases.
#
# The scale below is NOMINAL: 1.0, uncalibrated, i.e. today's product behaviour. Choosing a
# calibrated value is an owner decision and is deliberately not made here. Whatever is chosen
# must be expressed as a pKy1, because the same s_tire means 15.0*s here and 20.0*s in the
# Phase 3C audit scripts. See docs/calibration_base_reconciliation.md.
PRODUCT_TIRE_CALIBRATION_S_TIRE = 1.0
PRODUCT_TIRE_CALIBRATION_VERSION = "nominal_baseline_v1"
PRODUCT_TIRE_CALIBRATION_DATASET = "none"
PRODUCT_TIRE_CALIBRATION_PROVENANCE = (
    "Nominal manufacturer baseline; uncalibrated. The product's dynamic lap path applies no "
    "track calibration until one is approved."
)

# The 14-DOF lap path has the same problem the handling route had: the solve can run on a generic tyre
# coefficient set, and the product calibration below can scale whatever set is in effect. Neither was
# stated in the payload, so a lap time, a cross-validation delta or a manoeuvre metric came out with no
# way to tell which coefficients produced it. This statement rides in model_assumptions, which all four
# responses that apply the calibration now carry.
TYRE_SET_ASSUMED_MESSAGE = (
    "Tyre coefficients were not supplied: the generic set that ships with the solver was used. The lap "
    "time, the lateral g and the tyre envelopes are derived from it."
)
TYRE_SET_SUPPLIED_MESSAGE = (
    "Tyre coefficients were supplied in this request and used as written, apart from the product "
    "calibration noted here when one is in effect."
)


def _tyre_set_assumption(v_input) -> Dict[str, str]:
    """Which tyre set produced the numbers, and whether the product calibration scaled it.

    "Supplied" is read from the request, not from the built vehicle: _build_vehicle always hands
    LapSimVehicle a TireCoeffs(), defaulted from the request when one is there, so the vehicle's
    attribute is never None and cannot tell the two cases apart. The route's own fallback below is
    dead code for the same reason, which is why the request is the only honest signal.

    The calibration is reported from the value actually applied, not from whether the caller supplied
    coefficients. When PRODUCT_TIRE_CALIBRATION_S_TIRE is not 1.0 the coefficients in effect are not the
    ones the request carried, so the assumption has to be stated even for a supplied set. Reading the
    module constant here rather than caching it is what keeps the disclosure tied to the value.
    """
    scale = float(PRODUCT_TIRE_CALIBRATION_S_TIRE)
    supplied = v_input is not None and getattr(v_input, "tire_coeffs", None) is not None
    note = {
        "tire_set_source": "supplied" if supplied else "generic_default",
        "tire_set": TYRE_SET_SUPPLIED_MESSAGE if supplied else TYRE_SET_ASSUMED_MESSAGE,
    }
    if scale != 1.0:
        note["tire_calibration"] = (
            f"The coefficients in effect were scaled by the product tyre calibration factor {scale:g} "
            f"({PRODUCT_TIRE_CALIBRATION_VERSION}), so they are not the coefficient set as written, "
            "whether or not one was supplied."
        )
    return note


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic input models
# ─────────────────────────────────────────────────────────────────────────────

class MassPropertiesInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    total_mass:     Optional[float] = None   # kg
    h_cog:          Optional[float] = None   # m
    wheelbase:      Optional[float] = None   # m
    cog_dist_front: Optional[float] = None   # m
    track_front:    Optional[float] = None   # m
    track_rear:     Optional[float] = None   # m


class AeroMapInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    cl_base:      Optional[float] = None
    cd_base:      Optional[float] = None
    frontal_area: Optional[float] = None
    cop_fraction: Optional[float] = None
    cl_rh_sens:   Optional[float] = None


class PowertrainInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    gear_ratios:       Optional[List[float]] = None
    torque_curve_rpm:  Optional[List[float]] = None
    torque_curve_nm:   Optional[List[float]] = None
    rev_limit:         Optional[float]       = None
    wheel_radius:      Optional[float]       = None
    drivetrain_loss:   Optional[float]       = None
    shift_time_s:      Optional[float]       = None
    max_brake_force_n: Optional[float]       = None
    brake_front_bias:  Optional[float]       = None

    @model_validator(mode="after")
    def _refuse_impossible_powertrain(self):
        """Refuse values that cannot describe a car, naming the field.

        These are input bounds, not modelling choices: a wheel of zero radius, a rev limit at or
        below zero, and a drivetrain loss outside [0, 1) are not configurations. Past 1.0 the loss
        term inverts and a larger loss makes the car faster, which is why the upper bound is here.
        Nothing in src/suspensionlab/physics is touched: that module is frozen and input validation
        does not belong in it.
        """
        if self.rev_limit is not None and self.rev_limit <= 0.0:
            raise ValueError(
                f"powertrain.rev_limit must be greater than 0 rpm, got {self.rev_limit!r}")
        if self.wheel_radius is not None and self.wheel_radius <= 0.0:
            raise ValueError(
                f"powertrain.wheel_radius must be greater than 0 m, got {self.wheel_radius!r}")
        if self.drivetrain_loss is not None and not (0.0 <= self.drivetrain_loss < 1.0):
            raise ValueError(
                "powertrain.drivetrain_loss must be in [0, 1), got "
                f"{self.drivetrain_loss!r}")
        return self


class TireCoeffsInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    pCy1: Optional[float] = None
    pDy1: Optional[float] = None
    pEy1: Optional[float] = None
    pKy1: Optional[float] = None
    pKy2: Optional[float] = None
    pCx1: Optional[float] = None
    pDx1: Optional[float] = None
    pEx1: Optional[float] = None
    pKx1: Optional[float] = None


class SuspensionInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    k_spring_front:     Optional[float] = None   # N/m
    k_spring_rear:      Optional[float] = None   # N/m
    k_arb_front:        Optional[float] = None   # N/m
    k_arb_rear:         Optional[float] = None   # N/m
    motion_ratio_front: Optional[float] = None   # [-]
    motion_ratio_rear:  Optional[float] = None   # [-]
    ride_height_front:  Optional[float] = None   # mm
    ride_height_rear:   Optional[float] = None   # mm

    @model_validator(mode="after")
    def _refuse_impossible_suspension(self):
        """Refuse a suspension that cannot exist, naming the field.

        Input bounds, not modelling choices. A spring rate at or below zero is not a spring, and
        the floor below is the solver's own (``DynamicVehicleParams.__post_init__`` refuses under
        1,000 N/m): it is repeated here so the refusal can name the request field instead of
        arriving as a server fault from inside the parameter build. An anti-roll rate below zero
        is negative roll stiffness - the bar would make the car roll further - so it is refused
        rather than simulated.

        ``motion_ratio_*`` is deliberately not bounded. ``DynamicVehicleParams`` declares it and
        nothing in ``dynamic_lap_sim.py`` reads it, so on the 14-DOF path the field is inert; a
        bound here would imply a consequence the solver does not have.
        """
        for field_name, value in (
            ("suspension.k_spring_front", self.k_spring_front),
            ("suspension.k_spring_rear", self.k_spring_rear),
        ):
            if value is not None and value < 1_000.0:
                raise ValueError(
                    f"{field_name} must be at least 1,000 N/m, got {value!r}")
        for field_name, value in (
            ("suspension.k_arb_front", self.k_arb_front),
            ("suspension.k_arb_rear", self.k_arb_rear),
        ):
            if value is not None and value < 0.0:
                raise ValueError(
                    f"{field_name} must be greater than or equal to 0 N/m, got {value!r}")
        return self


class DifferentialInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    diff_type:            Optional[str]   = "OPEN"             # OPEN, LOCKED, LSD_TORQUE_BIASED, CLUTCH_PACK
    bias_ratio:           Optional[float] = 3.0                # Torque Bias Ratio for Torsen
    preload_nm:           Optional[float] = 60.0               # Static preload for Clutch Pack [N*m]
    ramp_angle_accel_deg: Optional[float] = 45.0               # Power ramp angle [deg]
    ramp_angle_decel_deg: Optional[float] = 60.0               # Coast ramp angle [deg]
    drivetrain_layout:    Optional[str]   = "RWD"              # RWD, FWD, AWD


class VehicleInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    # Legacy scalar overrides (backwards-compatible)
    mass:      Optional[float] = None
    aero_cl:   Optional[float] = None
    aero_cd:   Optional[float] = None
    max_power: Optional[float] = None   # W — scales torque curve proportionally

    # Sub-model overrides
    mass_props:   Optional[MassPropertiesInput] = None
    aero:         Optional[AeroMapInput]        = None
    powertrain:   Optional[PowertrainInput]     = None
    tire_coeffs:  Optional[TireCoeffsInput]     = None
    suspension:   Optional[SuspensionInput]     = None
    differential: Optional[DifferentialInput]   = None
    use_coupling: bool = False   # enable ride-height/aero coupling iteration
    tire_model:   Optional[str]  = None   # QUASI_STEADY or DYNAMIC
    tire_model_type: Optional[str] = None


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

_COUPLING_REFUSAL = (
    "use_coupling is not available: the coupled iteration needs a vehicle whose aero map is "
    "verified against ride height, and no profile this API can express declares one. Every "
    "vehicle here is built from one static cl_base/cd_base pair, so coupling would apply a "
    "race-car aero map to the vehicle that was sent. Omit use_coupling, or supply a measured "
    "ride-height aero map through a profile that declares it."
)


def _refuse_coupled_iteration(use_coupling: Any) -> None:
    """Fail closed on the coupled iteration, wherever the request expresses it.

    Two paths reach the solver: routes that parse a `VehicleInput` (through `_build_vehicle`) and
    `/lap-sim/simulate`, which hands a plain dict to the QSS solver. A guard on one of them is not
    a guard, so both call this.
    """
    if use_coupling:
        raise HTTPException(422, _COUPLING_REFUSAL)


def _build_vehicle(vehicle_input: Optional[VehicleInput]) -> LapSimVehicle:
    """Construct a LapSimVehicle from API input overrides."""
    # Fail closed on the coupled iteration. It evaluates a ride-height-dependent aero map, and no
    # vehicle this API can express owns one: every profile here is a single static cl_base/cd_base
    # pair, so turning coupling on applies a race-car aero map (the AeroMap default is cl 2.20 /
    # cd 0.90 over 1.60 m2) to whatever vehicle was sent. The frontend never sets this flag, so
    # refusing it costs no product surface; a direct API caller can, and a client-side default is
    # not a guard.
    if vehicle_input is not None:
        _refuse_coupled_iteration(vehicle_input.use_coupling)

    mp = MassProperties()
    ae = AeroMap()
    pt = PowertrainModel()
    tc = TireCoeffs()

    if vehicle_input is None:
        return LapSimVehicle(mass_props=mp, aero=ae, powertrain=pt, tire_coeffs=tc)

    v = vehicle_input

    # Legacy scalar overrides
    if v.mass is not None:
        mp.total_mass = v.mass
    if v.aero_cl is not None:
        ae.cl_base = v.aero_cl
    if v.aero_cd is not None:
        ae.cd_base = v.aero_cd
    if v.max_power is not None:
        # Scale torque curve to match requested peak power
        peak_current = PowertrainModel().max_power_w()
        scale = v.max_power / max(peak_current, 1.0)
        pt.torque_curve_nm = [t * scale for t in pt.torque_curve_nm]

    # Sub-model overrides
    if v.mass_props:
        m = v.mass_props
        if m.total_mass     is not None: mp.total_mass     = m.total_mass
        if m.h_cog          is not None: mp.h_cog          = m.h_cog
        if m.wheelbase      is not None: mp.wheelbase      = m.wheelbase
        if m.cog_dist_front is not None: mp.cog_dist_front = m.cog_dist_front
        if m.track_front    is not None: mp.track_front    = m.track_front
        if m.track_rear     is not None: mp.track_rear     = m.track_rear

    if v.aero:
        a = v.aero
        if a.cl_base      is not None: ae.cl_base      = a.cl_base
        if a.cd_base      is not None: ae.cd_base      = a.cd_base
        if a.frontal_area is not None: ae.frontal_area = a.frontal_area
        if a.cop_fraction is not None: ae.cop_fraction = a.cop_fraction
        if a.cl_rh_sens   is not None: ae.cl_rh_sens   = a.cl_rh_sens

    if v.powertrain:
        p = v.powertrain
        if p.gear_ratios       is not None: pt.gear_ratios       = p.gear_ratios
        if p.torque_curve_rpm  is not None: pt.torque_curve_rpm  = p.torque_curve_rpm
        if p.torque_curve_nm   is not None: pt.torque_curve_nm   = p.torque_curve_nm
        if p.rev_limit         is not None: pt.rev_limit         = p.rev_limit
        if p.wheel_radius      is not None: pt.wheel_radius      = p.wheel_radius
        if p.drivetrain_loss   is not None: pt.drivetrain_loss   = p.drivetrain_loss
        if p.shift_time_s      is not None: pt.shift_time_s      = p.shift_time_s
        if p.max_brake_force_n is not None: pt.max_brake_force_n = p.max_brake_force_n
        if p.brake_front_bias  is not None: pt.brake_front_bias  = p.brake_front_bias

    if v.tire_coeffs:
        t = v.tire_coeffs
        if t.pCy1 is not None: tc.pCy1 = t.pCy1
        if t.pDy1 is not None: tc.pDy1 = t.pDy1
        if t.pEy1 is not None: tc.pEy1 = t.pEy1
        if t.pKy1 is not None: tc.pKy1 = t.pKy1
        if t.pKy2 is not None: tc.pKy2 = t.pKy2
        if t.pCx1 is not None: tc.pCx1 = t.pCx1
        if t.pDx1 is not None: tc.pDx1 = t.pDx1
        if t.pEx1 is not None: tc.pEx1 = t.pEx1
        if t.pKx1 is not None: tc.pKx1 = t.pKx1

    sc = SuspensionConfig()
    if v.suspension:
        s = v.suspension
        if s.k_spring_front     is not None: sc.k_spring_front     = s.k_spring_front
        if s.k_spring_rear      is not None: sc.k_spring_rear      = s.k_spring_rear
        if s.k_arb_front        is not None: sc.k_arb_front        = s.k_arb_front
        if s.k_arb_rear         is not None: sc.k_arb_rear         = s.k_arb_rear
        if s.motion_ratio_front is not None: sc.motion_ratio_front = s.motion_ratio_front
        if s.motion_ratio_rear  is not None: sc.motion_ratio_rear  = s.motion_ratio_rear
        if s.ride_height_front  is not None: sc.ride_height_front  = s.ride_height_front
        if s.ride_height_rear   is not None: sc.ride_height_rear   = s.ride_height_rear

    # A drag area is the product of the two aero numbers, and the solver divides by it. Check it
    # here so a vehicle problem is reported as a vehicle problem: before this, a negative frontal
    # area reached the solver and either produced a plausible lap time or was reported as invalid
    # track or telemetry input.
    drag_area = float(ae.cd_base) * float(ae.frontal_area)
    if not drag_area > 0.0:
        # Raised as the vehicle envelope, not a ValueError: the routes wrap ValueError from the
        # solve step as "Invalid track or telemetry input", and a bad frontal area is not a track
        # problem. HTTPException is not a ValueError, so it passes through untouched.
        raise HTTPException(
            422,
            "Invalid vehicle parameters: aero.frontal_area and aero.cd_base must both be "
            f"positive (cd_base * frontal_area = {drag_area!r} m^2)")

    return LapSimVehicle(
        mass_props=mp, aero=ae, powertrain=pt, tire_coeffs=tc,
        suspension=sc, use_coupling=v.use_coupling,
    )


def _get_track_coordinates(distances, curvatures):
    """Numerically integrate track coordinates for 2D map visualization.

    Returns None when the integration fails. An empty coordinate set with closure_error_m=0.0
    was worse than no coordinates: it told the map the loop closed perfectly while drawing
    nothing.
    """
    try:
        from suspensionlab.physics.track_geometry import integrate_track_coordinates
        coords = integrate_track_coordinates(distances, curvatures)
        return coords.to_dict()
    except Exception as exc:
        logger.warning("Track coordinates could not be integrated: %s", exc)
        return None


def _track_coordinates_or_reason(distances, curvatures):
    """(coordinates, unavailable_reason) for the response, never a fake empty track."""
    if len(distances) < 2 or len(curvatures) < 2:
        return None, "the run produced fewer than two samples, so there is no track to draw"
    coords = _get_track_coordinates(distances, curvatures)
    if coords is None:
        return None, "track coordinates could not be integrated for this run"
    return coords, None


def _as_list(values):
    """numpy array or plain list -> list, without assuming either."""
    tolist = getattr(values, "tolist", None)
    return tolist() if callable(tolist) else list(values or [])


TRANSIENT_SOLVER_MODES = ("DYNAMIC_TRANSIENT_14DOF",)


def _is_transient_solver(result: Any) -> bool:
    """True for a result from the transient integrator, which computes no convergence measure."""
    mode = getattr(result, "solver_mode", None)
    if isinstance(mode, str) and mode in TRANSIENT_SOLVER_MODES:
        return True
    return type(result).__name__ == "DynamicLapResult"


def _served_convergence_flag(result: Any) -> Optional[bool]:
    """The convergence verdict the wire carries: None where the solver computed none."""
    if _is_transient_solver(result):
        return None
    return getattr(result, "solver_converged", None)


def _served_verdict_basis(result: Any) -> Optional[str]:
    """What the verdict was measured on, or why there is none."""
    if _is_transient_solver(result):
        return (
            "This solver integrates a transient lap and computes no convergence measure, so it reports "
            "no convergence verdict. Completion is not convergence: the run either reached the end of "
            "the lap or it stopped, and lap_completed says which."
        )
    return getattr(result, "verdict_basis", None)


def _result_to_dict(result, tyre_assumption: Optional[Dict[str, str]] = None) -> Dict:
    """Serialise LapSimResult to JSON-safe dict."""
    # Dynamic 14-DOF results carry their own honest serialiser: always expose
    # lap_completed / outcome, and never let an aborted run surface as a
    # converged lap with a lap time (Wave 5A-2).
    from suspensionlab.physics.dynamic_lap_sim import DynamicLapResult
    if isinstance(result, DynamicLapResult):
        d = result.to_dict()
        # Completion is not convergence. The transient solver computes no convergence measure and its
        # to_dict carries solver_converged = bool(lap_completed), which states one that was never
        # measured; the wire says None for a completed run and False for one that stopped, and the
        # basis says which of the two it is. The assignment itself is a frozen-file change and waits
        # for a re-certification batch - this is the served claim, which is what a reader acts on.
        d["solver_converged"] = None if result.lap_completed else False
        d["verdict_basis"] = _served_verdict_basis(result)
        # The frozen solver does not measure sectors: dynamic_lap_sim.py sets
        # sec_times = [total_time / n_sec] * n_sec, so these values are the lap
        # divided into equal parts and echoed back. A fabricated split must not
        # reach a consumer under the name "sector times".
        d.pop("sector_times_s", None)
        d.pop("sector_times", None)
        d["lap_is_cyclic"] = bool(result.solver_converged and result.lap_completed)
        if not result.lap_completed:
            d["solver_converged"] = False
            d["lap_time_s"] = None
            d["total_time_s"] = None
            d["status"] = "terminated"
        if tyre_assumption:
            d.setdefault("model_assumptions", {})
            if isinstance(d["model_assumptions"], dict):
                d["model_assumptions"].update(tyre_assumption)
        return d
    # Wave 14 item 1: never let a non-converged or incomplete closed-loop solve
    # read as a lap time. lap_completed / solver_converged come from the solver.
    # Identity tests, not truthiness: a result that states no convergence verdict (None) is not a
    # refusal, and must not be turned into one here. Only False refuses.
    if getattr(result, "lap_completed", True) is False or getattr(result, "solver_converged", None) is False:
        _coords, _unavailable = _track_coordinates_or_reason(result.distances, result.curvatures)
        d = {
            "status": "terminated" if not getattr(result, "lap_completed", True) else "not_converged",
            "model_version": result.model_version,
            "lap_completed": bool(getattr(result, "lap_completed", True)),
            # An aborted run is not a converged run, whatever the iteration said.
            "solver_converged": (
                None if getattr(result, "solver_converged", None) is None
                else bool(getattr(result, "solver_converged") and getattr(result, "lap_completed", True))
            ),
            "solver_warnings": list(getattr(result, "solver_warnings", []) or []),
            # The figure the verdict was measured on, on the failure path too: a refusal that does not
            # say how far off it was is not checkable.
            "closure_residual_ms": getattr(result, "closure_residual_ms", None),
            "cyclic_passes_used": getattr(result, "cyclic_passes_used", 0),
            "cyclic_tolerance_ms": getattr(result, "cyclic_tolerance_ms", None),
            # Machine-readable, so a consumer does not have to parse a sentence to know the numbers
            # describe a run that is not a cyclic lap.
            "lap_is_cyclic": False,
            "lap_time_s": None,
            "total_time_s": None,
            "max_speed_kmh": result.max_speed_kmh,
            "avg_speed_kmh": result.avg_speed_kmh,
            "telemetry": {
                # Aborted runs still expose their trace, but never a lap time.
                "distances": _as_list(result.distances),
                "speeds_ms": _as_list(result.speeds),
                "speeds_kmh": [float(v) * 3.6 for v in _as_list(result.speeds)],
                "lateral_g": _as_list(result.lateral_g),
                "longitudinal_g": _as_list(result.longitudinal_g),
                "curvatures": _as_list(result.curvatures),
            },
            "ggv": {},
            "track_coordinates": _coords,
            "track_map_unavailable": _unavailable,
        }
        return d

    _coords, _unavailable = _track_coordinates_or_reason(result.distances, result.curvatures)
    d = {
        "status": "success",
        "model_version": result.model_version,
        "lap_completed": bool(getattr(result, "lap_completed", True)),
        # Scalars
        "total_time_s":           result.total_time,
        "sector_times_s":         result.sector_times,
        "max_speed_kmh":          result.max_speed_kmh,
        "min_speed_kmh":          result.min_speed_kmh,
        "avg_speed_kmh":          result.avg_speed_kmh,
        "energy_used_kj":         result.energy_used_kj,
        "avg_power_kw":           result.avg_power_kw,
        "terminal_velocity_kmh":  result.terminal_velocity_kmh,
        "arb_balance":            result.arb_balance,
        # Per-segment arrays
        "telemetry": {
            "distances":           result.distances.tolist(),
            "speeds_ms":           result.speeds.tolist(),
            "speeds_kmh":          (result.speeds * 3.6).tolist(),
            "lateral_g":           result.lateral_g.tolist(),
            "longitudinal_g":      result.longitudinal_g.tolist(),
            "curvatures":          result.curvatures.tolist(),
            "gear_number":         result.gear_number.tolist(),
            "drive_force_n":       result.drive_force_n.tolist(),
            "aero_downforce_n":    result.aero_downforce_n.tolist(),
            "aero_drag_n":         result.aero_drag_n.tolist(),
            "wheel_load_fl_n":     result.wheel_loads_n[0].tolist(),
            "wheel_load_fr_n":     result.wheel_loads_n[1].tolist(),
            "wheel_load_rl_n":     result.wheel_loads_n[2].tolist(),
            "wheel_load_rr_n":     result.wheel_loads_n[3].tolist(),
            # Suspension attitude telemetry
            "pitch_deg":           result.pitch_deg.tolist(),
            "roll_deg":            result.roll_deg.tolist(),
            "ride_height_front_mm": result.ride_height_front.tolist(),
            "ride_height_rear_mm":  result.ride_height_rear.tolist(),
            # Tire utilization & force margins (Section 8)
            "tire_utilization_x":        result.tire_utilization_x.tolist() if len(result.tire_utilization_x) else [],
            "tire_utilization_y":        result.tire_utilization_y.tolist() if len(result.tire_utilization_y) else [],
            "tire_utilization_combined": result.tire_utilization_combined.tolist() if len(result.tire_utilization_combined) else [],
            "ax_available_ms2":          result.ax_available.tolist() if len(result.ax_available) else [],
            "ay_available_ms2":          result.ay_available.tolist() if len(result.ay_available) else [],
        },
        # GGV envelope & 3D surface
        "ggv": {
            "speeds_ms":          result.ggv_speeds.tolist()           if len(result.ggv_speeds)           else [],
            "ay_max_ms2":         result.ggv_ay_max.tolist()           if len(result.ggv_ay_max)           else [],
            "ax_accel_ms2":       result.ggv_ax_accel.tolist()         if len(result.ggv_ax_accel)         else [],
            "ax_brake_ms2":       result.ggv_ax_brake.tolist()         if len(result.ggv_ax_brake)         else [],
            "ay_frac":            result.ggv_ay_frac.tolist()          if hasattr(result, "ggv_ay_frac") and len(result.ggv_ay_frac) else [],
            "ax_accel_surface":   result.ggv_ax_accel_surface.tolist() if hasattr(result, "ggv_ax_accel_surface") and len(result.ggv_ax_accel_surface) else [],
            "ax_brake_surface":   result.ggv_ax_brake_surface.tolist() if hasattr(result, "ggv_ax_brake_surface") and len(result.ggv_ax_brake_surface) else [],
            "ggv_type":           getattr(result, "ggv_type", "INTERPOLATED_PRE_COMPUTED"),
        },
        # Diagnostics and transparency metadata
        # The transient 14-DOF solver computes no convergence measure: it integrates a lap and either
        # reaches the end or stops. Its result carries solver_converged = bool(lap_completed), which
        # states a convergence nothing measured. The wire therefore says None and the basis says why.
        # The assignment itself lives in a frozen physics file and waits for a re-certification batch;
        # this is the served claim, which is the one a reader acts on.
        "solver_converged":    _served_convergence_flag(result),
        "verdict_basis":       _served_verdict_basis(result),
        # True only when the run both completed and closed. The numbers are still reported either way;
        # this flag says whether they describe a cyclic lap. None for the transient solver for the same
        # reason solver_converged is None there: it computes no convergence, so it cannot say the lap
        # closed, and a derived True would restate the claim this change removes. Consumers read null
        # as "not claimed", which is what the lap-sim note already does.
        "lap_is_cyclic":       (None if _is_transient_solver(result)
                                else bool(result.solver_converged and getattr(result, "lap_completed", True))),
        "solver_warnings":     result.solver_warnings,
        # What the verdict was measured on. A converged run reports the residual it reached; an open
        # circuit reports None because no cyclic closure is required.
        "closure_residual_ms": getattr(result, "closure_residual_ms", None),
        "cyclic_passes_used":  getattr(result, "cyclic_passes_used", 0),
        "cyclic_tolerance_ms": getattr(result, "cyclic_tolerance_ms", None),
        "model_assumptions":   result.model_assumptions.to_dict() if hasattr(result, "model_assumptions") and hasattr(result.model_assumptions, "to_dict") else {},
        "simulation_metadata": result.simulation_metadata.to_dict() if hasattr(result, "simulation_metadata") and hasattr(result.simulation_metadata, "to_dict") else {},
        # 2D Circuit Track Coordinates (Phase 3)
        "track_coordinates": _coords,
        "track_map_unavailable": _unavailable,
    }
    # ERS telemetry (only if ERS was active — i.e. arrays are non-zero)
    import numpy as _np
    if len(result.ers_soc) > 0 and _np.any(result.ers_soc != 0):
        d["ers"] = {
            "lap_time_delta_s":   result.ers_lap_time_delta_s,
            "soc":                result.ers_soc.tolist(),
            "deploy_force_n":     result.ers_deploy_force_n.tolist(),
            "deploy_kw":          result.ers_deploy_kw.tolist(),
            "regen_kw":           result.ers_regen_kw.tolist(),
        }
    # Tire thermal telemetry (only if active)
    if len(result.tire_temp_fl) > 0 and _np.any(result.tire_temp_fl != 0):
        d["tire_thermal"] = {
            "temp_fl_c":  result.tire_temp_fl.tolist(),
            "temp_fr_c":  result.tire_temp_fr.tolist(),
            "temp_rl_c":  result.tire_temp_rl.tolist(),
            "temp_rr_c":  result.tire_temp_rr.tolist(),
            "mu_scale":   result.tire_mu_scale.tolist(),
        }
    return d



def _build_dynamic_vehicle_params(
    vehicle: LapSimVehicle,
    v_input: Optional[VehicleInput],
    tire_model: Optional[str] = None,
) -> DynamicVehicleParams:
    """Map LapSimVehicle and VehicleInput into authoritative DynamicVehicleParams."""
    mp = vehicle.mass_props
    ae = vehicle.aero
    pt = vehicle.powertrain
    sc = vehicle.suspension

    diff_cfg = DifferentialConfig()
    drivetrain = "RWD"
    tm = tire_model
    if v_input and v_input.differential:
        d = v_input.differential
        drivetrain = d.drivetrain_layout or "RWD"
        try:
            dtype = DifferentialType(d.diff_type)
        except Exception:
            dtype = DifferentialType.OPEN
        diff_cfg = DifferentialConfig(
            diff_type=dtype,
            bias_ratio=d.bias_ratio if d.bias_ratio is not None else 3.0,
            preload_nm=d.preload_nm if d.preload_nm is not None else 60.0,
            ramp_angle_accel_deg=d.ramp_angle_accel_deg if d.ramp_angle_accel_deg is not None else 45.0,
            ramp_angle_decel_deg=d.ramp_angle_decel_deg if d.ramp_angle_decel_deg is not None else 60.0,
        )

    if tm is None and v_input is not None:
        tm = v_input.tire_model or v_input.tire_model_type
    if tm is None:
        tm = "DYNAMIC"

    k_sp_f = sc.k_spring_front if sc and sc.k_spring_front else 65_000.0
    k_sp_r = sc.k_spring_rear if sc and sc.k_spring_rear else 85_000.0
    k_arb_f = sc.k_arb_front if sc and sc.k_arb_front else 25_000.0
    k_arb_r = sc.k_arb_rear if sc and sc.k_arb_rear else 18_000.0
    rh_f = sc.ride_height_front if sc and sc.ride_height_front else 30.0
    rh_r = sc.ride_height_rear if sc and sc.ride_height_rear else 55.0

    # Tire coefficients: the request's, when it supplied any, otherwise the nominal set.
    # The 14-DOF path used to drop them entirely, so a user who set pKy1 in the payload was
    # silently simulated with the nominal tire. The fallback is explicit here rather than
    # implicit in a dataclass default.
    tire_coeffs = vehicle.tire_coeffs if vehicle.tire_coeffs is not None else TireCoeffs()

    params = DynamicVehicleParams(
        mass_kg=mp.total_mass,
        wheelbase_m=mp.wheelbase,
        a_m=mp.cog_dist_front,
        b_m=max(0.5, mp.wheelbase - mp.cog_dist_front),
        tw_f_m=mp.track_front,
        tw_r_m=mp.track_rear,
        cg_height_m=mp.h_cog,
        cd_base=ae.cd_base,
        cl_base=ae.cl_base,
        frontal_area_m2=ae.frontal_area,
        gear_ratios=pt.gear_ratios,
        shift_time_s=pt.shift_time_s,
        rev_limit_rpm=pt.rev_limit,
        wheel_radius_m=pt.wheel_radius,
        k_spring_front_nm=k_sp_f,
        k_spring_rear_nm=k_sp_r,
        k_arb_front_nm=k_arb_f,
        k_arb_rear_nm=k_arb_r,
        ref_ride_height_front_mm=rh_f,
        ref_ride_height_rear_mm=rh_r,
        diff_rear=diff_cfg,
        drivetrain_layout=drivetrain,
        tire_model_type=tm.upper(),
        tire_coeffs=tire_coeffs,
    )
    # Single point where the product's dynamic (14-DOF) path applies its tire calibration.
    # The base is the codebase nominal (TireCoeffs.pKy1 = 15.0, and PKY1 = -15.0 in the
    # canonical .tir); the scale is nominal here until the owner picks a calibrated value.
    # See docs/calibration_base_reconciliation.md for why the base must be recorded and
    # why a published s_tire cannot be copied across bases.
    base_pky1 = float(params.tire_coeffs.pKy1)
    params.apply_tire_calibration(
        s_tire=PRODUCT_TIRE_CALIBRATION_S_TIRE,
        version=PRODUCT_TIRE_CALIBRATION_VERSION,
        dataset=PRODUCT_TIRE_CALIBRATION_DATASET,
        provenance=PRODUCT_TIRE_CALIBRATION_PROVENANCE,
    )
    # The frozen helper scales a hardcoded 15.0 nominal, so apply the scale to the stiffness
    # actually in effect afterwards. That keeps a caller-supplied base intact, and it leaves
    # apply_tire_calibration itself untouched: it is one of the 81 protected physics files,
    # and changing it is a re-certification decision, not part of this branch.
    params.tire_coeffs.pKy1 = base_pky1 * PRODUCT_TIRE_CALIBRATION_S_TIRE
    return params


def _extract_track_segments(request_data: Dict[str, Any]) -> List[TrackSegment]:
    """Parse track segments from request payload."""
    latitudes  = request_data.get("latitudes")
    longitudes = request_data.get("longitudes")
    distances  = request_data.get("distances")
    curvatures = request_data.get("curvatures")

    if latitudes and longitudes:
        if len(latitudes) != len(longitudes):
            raise HTTPException(400, "Latitude and longitude arrays must be the same length.")
        if len(latitudes) > MAX_GPS_POINTS:
            raise HTTPException(422, f"GPS track too long. Maximum {MAX_GPS_POINTS:,} points.")
        elevations = request_data.get("elevations")
        try:
            return parse_track_from_gps(latitudes, longitudes, elevations)
        except Exception as e:
            raise HTTPException(422, f"Failed to parse GPS track: {e}")

    elif distances and curvatures:
        if len(distances) != len(curvatures) and len(distances) != len(curvatures) + 1:
            raise HTTPException(400, "distances and curvatures must be compatible lengths.")
        elevations  = request_data.get("elevations")
        bank_angles = request_data.get("bank_angles")
        sectors     = request_data.get("sectors")
        try:
            return parse_track_from_curvature(distances, curvatures, elevations, bank_angles, sectors)
        except Exception as e:
            raise HTTPException(422, f"Failed to parse curvature track: {e}")

    else:
        raise HTTPException(400, "Provide either (latitudes + longitudes) or (distances + curvatures).")


# ─────────────────────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────────────────────

@router.post(
    "/lap-sim/simulate",
    summary="Coupled 3-Pass GGV & Closed-Loop QSS Lap Simulation",
    dependencies=[Depends(verify_api_key), Depends(RateLimiter("rate_limit_simulate"))],
)
async def simulate_lap_endpoint(
    request_data: Dict[str, Any],
    user: UserContext = Depends(verify_api_key),
    _limiter: Any = Depends(RateLimiter("rate_limit_simulate")),
    gate: Any = Depends(solver_gate),
):
    """
    Locked JSON Contract endpoint for Coupled 3-Pass GGV & Closed-Loop QSS Lap Solver.
    Supports:
      - Built-in tracks: 'spa', 'silverstone', 'monza', 'fsae_endurance'
      - Custom segment arrays: [{type, length_m, radius_m, banking_deg, grade_pct}]
      - Telemetry CSV / data: [{time_s, speed_ms, lat_g}]
      - Vehicle & Suspension parameters
    """
    # Refused before any track or vehicle work: /simulate hands the vehicle to the solver as a
    # plain dict, so it never passes through _build_vehicle and needs the same refusal here.
    _refuse_coupled_iteration(request_data.get("use_coupling"))
    _vehicle_payload = request_data.get("vehicle")
    if isinstance(_vehicle_payload, dict):
        _refuse_coupled_iteration(_vehicle_payload.get("use_coupling"))

    # 1. Track resolution
    mode_arg = str(request_data.get("mode", "")).lower().strip()
    track_arg = request_data.get("track", "spa")
    segments_arg = request_data.get("segments")
    telemetry_arg = request_data.get("telemetry")
    csv_data = request_data.get("csv_data")

    if mode_arg == "custom" and segments_arg:
        track_arg = None
    elif mode_arg == "csv" and (telemetry_arg or csv_data):
        track_arg = None
    elif segments_arg is not None and len(segments_arg) > 0:
        track_arg = None

    if isinstance(csv_data, str) and len(csv_data.strip()) > 0:
        import io, csv
        reader = csv.DictReader(io.StringIO(csv_data.strip()))
        rows = list(reader)
        if len(rows) > 0 and "time_s" in rows[0]:
            telemetry_arg = {
                "time_s": [float(r["time_s"]) for r in rows],
                "speed_ms": [float(r["speed_ms"]) for r in rows],
                "lat_g": [float(r["lat_g"]) for r in rows],
            }
    elif isinstance(csv_data, list) and len(csv_data) > 0:
        telemetry_arg = {
            "time_s": [float(r["time_s"]) for r in csv_data],
            "speed_ms": [float(r["speed_ms"]) for r in csv_data],
            "lat_g": [float(r["lat_g"]) for r in csv_data],
        }

    KNOWN_PRESETS = {"spa", "silverstone", "monza", "fsae_endurance", "spa_francorchamps", "silverstone_gp", "autodromo_nazionale_monza", "fsae"}
    is_preset_requested = isinstance(track_arg, str) and track_arg.lower().strip() in KNOWN_PRESETS
    # V2 Phase 3: opt-in documented elevation profile (Spa only; other circuits stay z = 0).
    if is_preset_requested and request_data.get("with_elevation") is True:
        track_arg = get_builtin_track(track_arg, with_elevation=True)

    # Backward compatibility: top-level distances and curvatures
    if not is_preset_requested and not segments_arg and not telemetry_arg and "distances" in request_data and "curvatures" in request_data:
        dists = request_data["distances"]
        curvs = request_data["curvatures"]
        if len(dists) > 10_000:
            raise HTTPException(422, "Track point count exceeds maximum 10,000 points.")
        track_arg = parse_track_from_curvature(
            dists,
            curvs,
            elevations=request_data.get("elevations"),
            bank_angles=request_data.get("bank_angles"),
            sectors=request_data.get("sectors"),
        )
    elif not is_preset_requested and not segments_arg and not telemetry_arg and "latitudes" in request_data and "longitudes" in request_data:
        lats = request_data["latitudes"]
        lons = request_data["longitudes"]
        if len(lats) > 10_000:
            raise HTTPException(422, "GPS track too long. Maximum 10,000 points.")
        track_arg = parse_track_from_gps(
            lats,
            lons,
            request_data.get("elevations"),
        )

    # 2. Vehicle & Suspension parameters
    vehicle_dict = dict(request_data.get("vehicle", {})) if isinstance(request_data.get("vehicle"), dict) else {}
    if "suspension" in request_data and isinstance(request_data["suspension"], dict):
        if "suspension" not in vehicle_dict:
            vehicle_dict["suspension"] = {}
        vehicle_dict["suspension"].update(request_data["suspension"])

    # Also top-level vehicle and suspension overrides
    all_param_keys = (
        "mass_kg", "mass", "total_mass", "weight_dist_front", "weight_dist_f", "weight_dist",
        "cg_height_m", "h_cog", "wheelbase_m", "wheelbase",
        "track_front_m", "track_f_m", "track_front", "track_rear_m", "track_r_m", "track_rear",
        "cl_total", "cl", "aero_cl", "cl_base", "cd_total", "cd", "aero_cd", "cd_base",
        "frontal_area_m2", "frontal_area", "aero_balance_front", "cop_front", "cop_fraction",
        "rho_air", "c_rr", "crr", "rolling_resistance",
        "k_spring_front_n_m", "k_spring_f", "k_spring_front", "front_spring_rate",
        "k_spring_rear_n_m", "k_spring_r", "k_spring_rear", "rear_spring_rate",
        "motion_ratio_front", "mr_f", "motion_ratio_rear", "mr_r",
        "static_rh_front_mm", "static_rh_rear_mm", "front_ride_height", "rear_ride_height",
        "k_arb_front_nm_rad", "k_arb_f", "k_arb_front", "front_arb",
        "k_arb_rear_nm_rad", "k_arb_r", "k_arb_rear", "rear_arb",
        "roll_center_front_m", "roll_center_f_m", "roll_center_front", "front_rc_height",
        "roll_center_rear_m", "roll_center_r_m", "roll_center_rear", "rear_rc_height",
        "camber_gain_front", "camber_gain_rear",
        "mu_0", "fz_nom_n", "Fz_nom", "k_load_sensitivity", "k_load", "tire_mu", "mu",
        "max_power_kw", "max_power", "gear_ratios", "final_drive",
        "max_rpm", "rev_limit", "wheel_radius_m", "wheel_radius",
        "drivetrain_efficiency", "drivetrain_loss", "shift_time_s",
        "max_brake_force_n", "max_brake_force", "brake_bias_front", "brake_bias_f", "brake_front_bias",
    )
    for k in all_param_keys:
        if k in request_data and k not in vehicle_dict:
            vehicle_dict[k] = request_data[k]

    is_closed = bool(request_data.get("is_closed", True))

    import asyncio
    loop = asyncio.get_running_loop()

    # Interactive solves skip the ~25-lap setup-response surface unless the
    # caller explicitly asks for it (include_surface=true): ~0.5-1.5 s instead
    # of 21-51 s.
    include_surface = bool(request_data.get("include_surface", False))
    try:
        sim_res = await run_with_timeout(
            "v1.lap_sim",
            loop.run_in_executor(
                None,
                lambda: simulate_lap(
                    vehicle=vehicle_dict,
                    track=track_arg,
                    segments=segments_arg,
                    telemetry=telemetry_arg,
                    is_closed=is_closed,
                    compute_surface=include_surface,
                ),
            ),
        )
    except HTTPException:
        raise
    except ValueError as e:
        # Structured 422 for unusable telemetry/segment input (never a silent
        # built-in-track substitution).
        raise HTTPException(422, f"Invalid track or telemetry input: {e}")
    except Exception as e:
        logger.error(f"Lap simulation failed: {e}")
        raise HTTPException(500, "Simulation failed due to numerical convergence or invalid input parameters.")

    # Build locked contract output
    response_payload = sim_res.to_contract_dict()

    # Add backward-compatible fields
    response_payload.update({
        "status": "success",
        "detected_speed_units": getattr(sim_res, "detected_speed_units", None),
        "total_time_s": sim_res.lap_time_s,
        "front_lltd_pct": round(float(sim_res.front_lltd_pct), 1),
        "min_rh_front_mm": sim_res.min_rh_front_mm,
        "min_rh_rear_mm": sim_res.min_rh_rear_mm,
        "bottoming_events_count": sim_res.bottoming_events_count,
        "setup_surface": sim_res.setup_surface,
        "aero_drag_energy_kj": sim_res.aero_drag_energy_kj,
        "rolling_energy_kj": sim_res.rolling_energy_kj,
        "braking_energy_kj": sim_res.braking_energy_kj,
        "energy_balance_error_pct": sim_res.energy_balance_error_pct,
        "max_roll_deg": sim_res.max_roll_deg,
        "max_pitch_deg": sim_res.max_pitch_deg,
        "telemetry": {
            "distances": sim_res.trace["s_m"],
            "speeds_ms": [s / 3.6 for s in sim_res.trace["speed_kmh"]],
            "speeds_kmh": sim_res.trace["speed_kmh"],
            "lateral_g": sim_res.trace["lat_g"],
            "longitudinal_g": sim_res.trace["long_g"],
            "throttle_pct": sim_res.trace["throttle_pct"],
            "brake_pct": sim_res.trace["brake_pct"],
            "gear_number": sim_res.trace["gear"],
            "aero_downforce_n": sim_res.trace["downforce_n"],
            "limiting_factor": sim_res.trace["limiting_factor"],
            "ride_height_front_mm": sim_res.trace.get("ride_height_front_mm", []),
            "ride_height_rear_mm": sim_res.trace.get("ride_height_rear_mm", []),
            "pitch_deg": sim_res.trace.get("pitch_deg", []),
            "roll_deg": sim_res.trace.get("roll_deg", []),
            "z_m": sim_res.trace.get("z_m", []),
            "dz_ds": sim_res.trace.get("dz_ds", []),
            "kappa_z_per_m": sim_res.trace.get("kappa_z_per_m", []),
            "vertical_g": sim_res.trace.get("vertical_g", []),
            "vertical_load_delta_n": sim_res.trace.get("vertical_load_delta_n", []),
            "compression_mm": sim_res.trace.get("compression_mm", []),
            "compression_front_mm": sim_res.trace.get("compression_front_mm", []),
            "compression_rear_mm": sim_res.trace.get("compression_rear_mm", []),
        },
        "ggv": {
            "speeds_kmh": sim_res.ggv_envelope["speeds_kmh"],
            "max_lat_g": sim_res.ggv_envelope["max_lat_g"],
            "max_accel_g": sim_res.ggv_envelope["max_accel_g"],
            "max_brake_g": sim_res.ggv_envelope["max_brake_g"],
            "ay_max_g": sim_res.ggv_envelope.get("ay_max_g", sim_res.ggv_envelope["max_lat_g"]),
            "ax_accel_g": sim_res.ggv_envelope.get("ax_accel_g", sim_res.ggv_envelope["max_accel_g"]),
            "ax_brake_g": sim_res.ggv_envelope.get("ax_brake_g", sim_res.ggv_envelope["max_brake_g"]),
        },
        "track_coordinates": {
            "x": sim_res.trace["x_m"],
            "y": sim_res.trace["y_m"],
        },
    })

    return response_payload


class WhyChainRequest(BaseModel):
    """Setup A vs B levers. Lever names are LapSimVehicleParams attributes."""
    model_config = ConfigDict(extra="forbid")
    setup_a: Dict[str, float]
    setup_b: Dict[str, float]
    track: str = "spa"
    corner: Optional[Dict[str, float]] = None
    base_vehicle: Optional[Dict[str, Any]] = None


@router.post(
    "/lap-sim/why-chain",
    summary="Deterministic coupled QSS Why Chain (Setup A vs B)",
)
async def why_chain_endpoint(
    body: WhyChainRequest,
    user: UserContext = Depends(verify_api_key),
    _limiter: Any = Depends(RateLimiter("rate_limit_simulate")),
):
    """Numbers, units and solver sources only. Unreachable links return NOT_MODELED."""
    from suspensionlab.physics.why_chain import compute_why_chain
    import asyncio
    import functools
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(None, functools.partial(
            compute_why_chain, body.setup_a, body.setup_b, track=body.track,
            corner=body.corner, base_vehicle=body.base_vehicle))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _solve_dynamic_lap_payload(request_data: Dict[str, Any]) -> Dict[str, Any]:
    """One 14-DOF solve, synchronously, as a plain dict.

    Shared by the synchronous route and the submit-then-poll route, so both run
    exactly the same code path and produce exactly the same numbers. Nothing in
    here changes the solver: it is the same build_recording_simulator +
    solve_dynamic_lap pair the route used inline before, with the same thinning
    and the same exact-peak buckets.
    """
    segments = _extract_track_segments(request_data)

    v_input = None
    if "vehicle" in request_data:
        try:
            v_input = VehicleInput(**request_data["vehicle"])
        except Exception as e:
            raise ValueError(f"Invalid vehicle parameters: {e}")
    vehicle = _build_vehicle(v_input)

    dyn_track = DynamicTrackModel(
        distances=np.array([s.distance for s in segments]),
        curvatures=np.array([s.curvature for s in segments]),
        elevations=np.array([s.elevation for s in segments]),
        bank_angles=np.array([s.bank_angle for s in segments]),
    )
    dyn_params = _build_dynamic_vehicle_params(
        vehicle, v_input, tire_model=request_data.get("tire_model") or request_data.get("tire_model_type")
    )
    from suspensionlab.physics.dynamic_lap_telemetry import build_recording_simulator
    from suspensionlab.backend.api.lap_sim_wire import THIN_FACTOR, bucket_extrema, thin_payload

    dyn_sim = build_recording_simulator(params=dyn_params)
    result = solve_dynamic_lap(dyn_sim, dyn_track)

    payload = _result_to_dict(result, _tyre_set_assumption(v_input))
    telemetry = payload.setdefault("telemetry", {})
    telemetry.update(thin_payload(dyn_sim.channels_payload()))

    times = result.times if hasattr(result, "times") else None
    if times is not None and len(times):
        telemetry["channel_times_s"] = [float(t) for t in list(times)[::THIN_FACTOR]]
    for corner, key in enumerate(("fl", "fr", "rl", "rr")):
        loads = list(result.wheel_loads_n[corner])
        if not loads:
            continue
        mins, maxs = bucket_extrema(loads)
        telemetry[f"wheel_load_{key}_n_min"] = mins
        telemetry[f"wheel_load_{key}_n_max"] = maxs
    return payload


@router.post("/lapsim/run", responses=_QUOTA_RESPONSES)
@router.post("/lap-sim/run", responses=_QUOTA_RESPONSES)
@router.post("/run", responses=_QUOTA_RESPONSES)
async def run_lap_sim(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
    # The monthly quota, checked as a dependency so it refuses before the body is parsed and
    # before any solver work, and charged only once an answer exists. This route carried only a
    # trial check, so an account at its cap kept solving here while /lap-sim/simulate refused it,
    # and nothing on this path advanced the monthly counter at all. The check and the charge are
    # separate calls on purpose: a 422 on a malformed body or a 500 from the solver must cost
    # nothing, which is the rule #572 set for the synchronous routes.
    _quota: Any = Depends(simulation_quota_admission),
):
    """Run a QSS lap synchronously, or submit a 14-DOF lap as a polled job.

    A 14-DOF lap takes about two minutes on the free API instance and the studio's
    own proxy cuts a held-open request at 30 s, so that path is a job: the request
    answers 202 with a run id and the page polls GET /lapsim/runs/{run_id}.
    Send "async_run": false to keep the old synchronous answer.

    Refusals, in the order they can arrive:

    * 402 - the month's allowance is spent. Terminal until the plan is upgraded or
      simulation credits are bought. Checked before the body is parsed, so a bad
      request at the cap answers 402 rather than a validation error.
    * 429 - the per-account inline concurrency cap: another run from this account
      is still in flight. Transient, safe to retry once it finishes, and not a
      rate-limit window.
    * 400/422 - the input itself is wrong. A rejected request is not charged: the
      run is recorded only once an answer exists, so a mistyped payload costs
      nothing.
    """
    trial_charge = None
    trial_user = None
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService

        # This is a read: it asks whether the account may run at all. The charge
        # itself is recorded only after the run has been admitted below, so a run
        # the API refuses (429, one already in flight) is never billed.
        await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
        trial_user = user
        # What this run will cost, recorded on the job so that a run the
        # infrastructure destroys can be given back, and only that run.
        trial_charge = {
            "user_id": str(getattr(user, "user_id", "") or ""),
            "organization_id": (
                str(user.organization_id) if getattr(user, "organization_id", None) else None
            ),
            "runs": 1,
        }

    # Solver Mode Selection
    solver_mode = str(request_data.get("solver_mode", FAST_QUASI_STEADY)).upper()
    dynamic = solver_mode in ("DYNAMIC", "DYNAMIC_TRANSIENT_14DOF", "TRANSIENT", "HIGH_FIDELITY_LAP")

    async def charge_admitted_run() -> None:
        """Bill the trial execution, once the run has been admitted.

        Called on both paths: a submitted job after ``submit`` returned, and a
        synchronous lap, which nothing can refuse once the request is here.
        """
        if trial_user is None:
            return
        from suspensionlab.backend.services.trial_service import TrialService

        await TrialService.record_trial_usage(db, trial_user, action="simulate", delta=1)

    import asyncio
    loop = asyncio.get_running_loop()

    if dynamic and request_data.get("async_run", True):
        from suspensionlab.backend.services import lapsim_runs
        from suspensionlab.backend.services.compute_governance import PLAN_QUOTAS

        plan = str(getattr(user, "plan", None) or getattr(user, "plan_tier", None) or "free").lower()
        quota = PLAN_QUOTAS.get(plan, PLAN_QUOTAS["free"]).max_concurrent_jobs
        try:
            job = await lapsim_runs.submit(
                db,
                user_id=uuid.UUID(str(user.user_id)),
                team_id=uuid.UUID(str(user.team_id)) if getattr(user, "team_id", None) else None,
                request_data=request_data,
                solver=_solve_dynamic_lap_payload,
                max_concurrent=quota,
                trial_charge=trial_charge,
            )
        except lapsim_runs.LapRunBusy as busy:
            raise HTTPException(429, str(busy))
        # Admitted, so now it is billed. One execution, once.
        await charge_admitted_run()
        await record_simulation_usage(db, str(user.user_id))
        return JSONResponse(
            status_code=202,
            content={
                "run_id": str(job.id),
                "status": "queued",
                "poll": f"/api/v1/lapsim/runs/{job.id}",
            },
        )

    # Nothing refuses a synchronous lap once the request is here, so it is billed
    # before the solver runs, exactly as it was before the charge order changed.
    await charge_admitted_run()

    dynamic_payload = None
    try:
        if dynamic:
            dynamic_payload = await loop.run_in_executor(
                None, _solve_dynamic_lap_payload, request_data
            )
            segments = None
        else:
            segments = _extract_track_segments(request_data)
            v_input = None
            if "vehicle" in request_data:
                try:
                    v_input = VehicleInput(**request_data["vehicle"])
                except Exception as e:
                    raise HTTPException(422, f"Invalid vehicle parameters: {e}")
            vehicle = _build_vehicle(v_input)
            result = await loop.run_in_executor(None, solve_lap, vehicle, segments)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(422, f"Invalid track or telemetry input: {e}")
    except Exception as e:
        logger.error(f"Lap simulation failed: {e}")
        raise HTTPException(500, "Simulation failed due to numerical convergence or invalid input parameters.")

    # The answer exists, so the run is charged. Nothing above this line spends a run.
    await record_simulation_usage(db, str(user.user_id))
    return dynamic_payload if dynamic else _result_to_dict(result)


@router.get("/lapsim/runs/{run_id}")
@router.get("/lap-sim/runs/{run_id}")
async def get_lap_run(
    run_id: str,
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Poll one submitted 14-DOF run.

    Answers only what the jobs table holds: queued, running, the finished payload,
    or the failure with the solver's own words. A run whose heartbeat stopped is
    reported as failed with that reason rather than as running forever.
    """
    from suspensionlab.backend.services import lapsim_runs

    try:
        rid = uuid.UUID(run_id)
    except (ValueError, AttributeError):
        raise HTTPException(404, "No such run.")
    view = await lapsim_runs.read_status(db, uuid.UUID(str(user.user_id)), rid)
    if view is None:
        raise HTTPException(404, "No such run.")
    return view


@router.post("/lapsim/cross_validate")
@router.post("/lap-sim/cross-validate")
async def cross_validate_lap_sim(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Execute and cross-validate Fast QSS with 14-DOF Dynamic simulation on the same circuit."""
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="simulate", delta=2)
        await TrialService.record_trial_usage(db, user, action="simulate", delta=2)

    segments = _extract_track_segments(request_data)

    v_input = None
    if "vehicle" in request_data:
        try:
            v_input = VehicleInput(**request_data["vehicle"])
        except Exception as e:
            raise HTTPException(422, f"Invalid vehicle parameters: {e}")

    vehicle = _build_vehicle(v_input)

    import asyncio
    loop = asyncio.get_running_loop()

    try:
        # 1. Fast QSS Pass
        res_qss = await loop.run_in_executor(None, solve_lap, vehicle, segments)

        # 2. Dynamic 14-DOF Pass
        track_dist = np.array([s.distance for s in segments])
        track_curv = np.array([s.curvature for s in segments])
        track_elev = np.array([s.elevation for s in segments])
        track_bank = np.array([s.bank_angle for s in segments])
        dyn_track = DynamicTrackModel(
            distances=track_dist,
            curvatures=track_curv,
            elevations=track_elev,
            bank_angles=track_bank,
        )
        dyn_params = _build_dynamic_vehicle_params(
            vehicle, v_input, tire_model=request_data.get("tire_model") or request_data.get("tire_model_type")
        )
        dyn_sim = DynamicLapSimulator(params=dyn_params)
        res_dyn = await loop.run_in_executor(None, solve_dynamic_lap, dyn_sim, dyn_track)

        # 3. Cross-Validation Delta Decomposition
        cross_val = cross_validate_qss_and_transient(res_qss, res_dyn)

        return {
            "status": "success",
            "qss": _result_to_dict(res_qss),
            "dyn": _result_to_dict(res_dyn, _tyre_set_assumption(v_input)),
            "cross_validation": cross_val.to_dict(),
        }
    except ValueError as e:
        # The physics layer refuses input it cannot represent by raising ValueError with the
        # field in the sentence ("Spring stiffness must be at least 1,000 N/m."). That is a
        # refusal of what was sent, not a fault in here, so it goes back as 422 carrying the
        # solver's own words. Before this branch the blanket handler below turned it into a 500
        # telling the caller to read server logs they cannot see.
        raise HTTPException(422, f"Invalid simulation input: {e}")
    except Exception as e:
        logging.getLogger(__name__).exception("Cross-validation simulation failed")
        raise HTTPException(500, "Cross-validation simulation failed. See server logs with the request id.")


def _refuse_impossible_maneuver_inputs(initial_speed_mps: float, params: dict) -> None:
    """Refuse a maneuver that cannot be run, naming the field.

    Measured on master cb7fcab, before this guard: ``initial_speed_mps`` of 0 and of -5 both
    returned 200 "success" with a step-steer transient and a peak front lateral force of 463 N
    and 468 N - force from a car that is not moving, or is moving backwards. ``parameters.
    duration_s`` of 0 or -1 came back as a 500 "Maneuver simulation failed", a server fault for
    a value the caller sent.

    Both are impossibilities rather than modelling choices: a handling maneuver starts from a
    forward speed and runs for a positive time. What that speed or duration should be is not
    bounded here.
    """
    if not initial_speed_mps > 0.0:
        raise HTTPException(
            422,
            "Invalid maneuver parameters: initial_speed_mps must be greater than 0 m/s (a "
            f"handling maneuver starts from a forward speed), got {initial_speed_mps!r}")
    duration = params.get("duration_s") if isinstance(params, dict) else None
    if isinstance(duration, (int, float)) and not isinstance(duration, bool) and not duration > 0.0:
        raise HTTPException(
            422,
            "Invalid maneuver parameters: parameters.duration_s must be greater than 0 s, "
            f"got {duration!r}")


@router.post("/lapsim/maneuver")
@router.post("/lap-sim/maneuver")
async def run_handling_maneuver(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Execute standardized time-domain vehicle handling maneuver (step steer, ramp, sine sweep, etc.)."""
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
        await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

    v_input = None
    if "vehicle" in request_data:
        try:
            v_input = VehicleInput(**request_data["vehicle"])
        except Exception as e:
            raise HTTPException(422, f"Invalid vehicle parameters: {e}")

    vehicle = _build_vehicle(v_input)

    maneuver_type = request_data.get("maneuver_type", "STEP_STEER")
    initial_speed_mps = float(request_data.get("initial_speed_mps", 30.0))
    params = request_data.get("parameters", {})
    _refuse_impossible_maneuver_inputs(initial_speed_mps, params)

    import asyncio
    loop = asyncio.get_running_loop()

    try:
        # The parameter set is built inside the handler on purpose: it is where the physics layer
        # refuses values it cannot represent, and a refusal raised before the handler is a 500 by
        # the time the caller sees it.
        dyn_params = _build_dynamic_vehicle_params(
            vehicle, v_input, tire_model=request_data.get("tire_model") or request_data.get("tire_model_type")
        )
        sim = DynamicLapSimulator(params=dyn_params)
        res = await loop.run_in_executor(
            None,
            lambda: solve_transient_maneuver(sim, maneuver_type=maneuver_type, initial_speed_mps=initial_speed_mps, **params)
        )
        payload = res.to_dict()
        payload.setdefault("model_assumptions", {})
        if isinstance(payload["model_assumptions"], dict):
            payload["model_assumptions"].update(_tyre_set_assumption(v_input))
        return payload
    except ValueError as e:
        # A ValueError out of the physics layer is a refusal of the request - an unknown
        # maneuver type, an unimplemented driver model, a parameter set that cannot describe a
        # car - and its sentence already names what was wrong. It must not be collapsed into
        # "Maneuver simulation failed. See server logs", which is what the caller got before.
        raise HTTPException(422, f"Invalid simulation input: {e}")
    except Exception as e:
        logging.getLogger(__name__).exception("Maneuver simulation failed")
        raise HTTPException(500, "Maneuver simulation failed. See server logs with the request id.")


@router.post("/lapsim/maneuver/compare")
@router.post("/lap-sim/maneuver/compare")
async def compare_handling_maneuver_endpoint(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Compare vehicle handling maneuver under QUASI_STEADY vs DYNAMIC tire relaxation."""
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
        await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

    v_input = None
    if "vehicle" in request_data:
        try:
            v_input = VehicleInput(**request_data["vehicle"])
        except Exception as e:
            raise HTTPException(422, f"Invalid vehicle parameters: {e}")

    vehicle = _build_vehicle(v_input)

    maneuver_type = request_data.get("maneuver_type", "STEP_STEER")
    initial_speed_mps = float(request_data.get("initial_speed_mps", 30.0))
    params = request_data.get("parameters", {})
    _refuse_impossible_maneuver_inputs(initial_speed_mps, params)

    import asyncio
    loop = asyncio.get_running_loop()

    try:
        dyn_params = _build_dynamic_vehicle_params(vehicle, v_input)
        sim = DynamicLapSimulator(params=dyn_params)
        res = await loop.run_in_executor(
            None,
            lambda: compare_quasi_steady_vs_dynamic(sim, maneuver_type=maneuver_type, initial_speed_mps=initial_speed_mps, **params)
        )
        if isinstance(res, dict):
            res.setdefault("model_assumptions", {})
            if isinstance(res["model_assumptions"], dict):
                res["model_assumptions"].update(_tyre_set_assumption(v_input))
        return res
    except ValueError as e:
        # Same rule as the maneuver route: the physics layer's ValueError names the field, so it
        # is the caller's input being refused rather than this server failing.
        raise HTTPException(422, f"Invalid simulation input: {e}")
    except Exception as e:
        logging.getLogger(__name__).exception("Maneuver comparison failed")
        raise HTTPException(500, "Maneuver comparison failed. See server logs with the request id.")


@router.post("/lapsim/upload_gpx")
@router.post("/lap-sim/upload_gpx")
@router.post("/upload_gpx")
async def upload_gpx(
    file: UploadFile = File(...),
    user=Depends(verify_api_key),
):
    """Parse a GPX file into lat/lon/elevation arrays ready for /lapsim/run."""
    if not file.filename.lower().endswith(".gpx"):
        raise HTTPException(400, "Only .gpx files are supported.")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "File too large. Maximum size is 5 MB.")

    try:
        import asyncio
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, ET.fromstring, content)

        gpx = await loop.run_in_executor(None, gpxpy.parse, content)
        lats, lons, elevs = [], [], []
        point_count = 0

        for track in gpx.tracks:
            for segment in track.segments:
                for point in segment.points:
                    point_count += 1
                    if point_count > MAX_GPS_POINTS:
                        raise ValueError(f"GPX track too long. Maximum {MAX_GPS_POINTS:,} points.")
                    lats.append(point.latitude)
                    lons.append(point.longitude)
                    elevs.append(point.elevation or 0.0)

        return {"latitudes": lats, "longitudes": lons, "elevations": elevs, "n_points": point_count}

    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(400, f"Failed to parse GPX: {e}")


@router.get("/lapsim/ggv")
@router.get("/lap-sim/ggv")
@router.get("/ggv")
async def get_ggv_envelope(
    mass: float = 800.0,
    aero_cl: float = 1.8,
    aero_cd: float = 0.95,
    n_speeds: int = 40,
    user=Depends(verify_api_key),
    gate: Any = Depends(solver_gate),
):
    """Return the pre-computed GGV envelope for a vehicle configuration.

    Useful for visualising the performance envelope on the frontend
    without running a full lap simulation.
    """
    vehicle = LapSimVehicle()
    vehicle.mass_props.total_mass = mass
    vehicle.aero.cl_base = aero_cl
    vehicle.aero.cd_base = aero_cd

    import asyncio
    loop = asyncio.get_running_loop()

    try:
        n_speeds = min(max(n_speeds, 10), 80)
        await loop.run_in_executor(None, lambda: vehicle.build_ggv(n_speeds=n_speeds))
    except Exception as e:
        logging.getLogger(__name__).exception("GGV computation failed")
        raise HTTPException(500, "GGV computation failed. See server logs with the request id.")

    return {
        "speeds_ms":          vehicle._ggv_speeds.tolist(),
        "speeds_kmh":         (vehicle._ggv_speeds * 3.6).tolist(),
        "ay_max_ms2":         vehicle._ggv_ay_max.tolist(),
        "ax_accel_ms2":       vehicle._ggv_ax_accel[:, 0].tolist(),
        "ax_brake_ms2":       vehicle._ggv_ax_brake[:, 0].tolist(),
        "ay_frac":            vehicle._ggv_ay_frac.tolist() if vehicle._ggv_ay_frac is not None else [],
        "ax_accel_surface":   vehicle._ggv_ax_accel.tolist() if vehicle._ggv_ax_accel is not None else [],
        "ax_brake_surface":   vehicle._ggv_ax_brake.tolist() if vehicle._ggv_ax_brake is not None else [],
        "ggv_type":           "INTERPOLATED_PRE_COMPUTED",
        "terminal_velocity_kmh": float(vehicle.terminal_velocity() * 3.6),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Setup sensitivity endpoint — the "intelligence platform" core
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/lapsim/sensitivity",
             summary="Vehicle setup sensitivity analysis (ARB, ride height, springs)")
@router.post("/lap-sim/sensitivity",
             summary="Vehicle setup sensitivity analysis (ARB, ride height, springs)")
async def setup_sensitivity(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    gate: Any = Depends(solver_gate),
):
    """Compute setup sensitivity: how does changing suspension settings affect
    load transfer, aero balance, and understeer tendency?

    This is the core of the Vehicle Dynamics Intelligence Platform (Issue 11).
    Does NOT run a full lap simulation — returns analytical sensitivity results
    in milliseconds, suitable for real-time setup tuning.

    Request body (JSON)
    -------------------
    vehicle           : { ... }           Vehicle config (same as /run)
    speed_ms          : float             Representative speed [m/s] (default 50)
    lateral_g         : float             Representative cornering g (default 2.0)
    delta_arb_front   : float             ARB stiffness perturbation [N/m] (default 5000)
    delta_ride_height : float             Ride height perturbation [mm] (default 5.0)

    Response
    --------
    {
        "arb_balance"              : { baseline, perturbed, delta_lt_front, understeer_tendency },
        "ride_height_sensitivity"  : { delta_downforce_total, delta_df_front, delta_df_rear },
        "suspension_info"          : { k_spring_front, k_spring_rear, k_arb_front, k_arb_rear,
                                       roll_stiffness_front, roll_stiffness_rear, ... },
        "operating_point"          : { speed_ms, lateral_g, q_dynamic },
    }
    """
    v_input = None
    if "vehicle" in request_data:
        try:
            v_input = VehicleInput(**request_data["vehicle"])
        except Exception as e:
            raise HTTPException(422, f"Invalid vehicle parameters: {e}")

    vehicle = _build_vehicle(v_input)
    mp  = vehicle.mass_props
    sus = vehicle.suspension

    speed_ms          = float(request_data.get("speed_ms",          50.0))
    lateral_g_val     = float(request_data.get("lateral_g",          2.0))
    delta_arb_front   = float(request_data.get("delta_arb_front",  5_000.0))
    delta_ride_height = float(request_data.get("delta_ride_height",    5.0))
    ay                = lateral_g_val * 9.81

    # ARB sensitivity
    arb_sens = vehicle.arb_sensitivity(
        v=speed_ms, ay=ay, delta_arb_front_nm=delta_arb_front
    )

    # Ride height sensitivity
    rh_sens = vehicle.ride_height_sensitivity(
        v=speed_ms, delta_rh_mm=delta_ride_height
    )

    # Suspension info
    K_phi_f = sus.roll_stiffness_front(mp.track_front)
    K_phi_r = sus.roll_stiffness_rear(mp.track_rear)
    K_theta = sus.pitch_stiffness(mp.wheelbase, a=mp.cog_dist_front, b=mp.b)


    q_dyn = 0.5 * vehicle.aero.rho_air * speed_ms ** 2

    # The bars' own share of roll stiffness, on the same k_arb * track^2 term that
    # roll_stiffness_front/rear use for the bar. Kept here rather than in the page so the
    # arithmetic lives where the stiffness is computed. None when the car has no bar at all.
    k_arb_phi_front = sus.k_arb_front * mp.track_front ** 2
    k_arb_phi_rear = sus.k_arb_rear * mp.track_rear ** 2
    k_arb_phi_total = k_arb_phi_front + k_arb_phi_rear
    arb_only_share = round(k_arb_phi_front / k_arb_phi_total, 4) if k_arb_phi_total > 0 else None

    return {
        "arb_balance":            arb_sens,
        "ride_height_sensitivity": rh_sens,
        "suspension_info": {
            "k_spring_front_nm":         sus.k_spring_front,
            "k_spring_rear_nm":          sus.k_spring_rear,
            "k_arb_front_nm":            sus.k_arb_front,
            "k_arb_rear_nm":             sus.k_arb_rear,
            "motion_ratio_front":        sus.motion_ratio_front,
            "motion_ratio_rear":         sus.motion_ratio_rear,
            "ride_height_front_mm":      sus.ride_height_front,
            "ride_height_rear_mm":       sus.ride_height_rear,
            "roll_stiffness_front_nmrad": round(K_phi_f, 0),
            "roll_stiffness_rear_nmrad":  round(K_phi_r, 0),
            "roll_stiffness_total_nmrad": round(K_phi_f + K_phi_r, 0),
            "pitch_stiffness_nmrad":      round(K_theta, 0),
            "arb_balance_fraction":       round(arb_sens["baseline_arb_balance"], 4),
            "arb_roll_stiffness_front_nmrad": round(k_arb_phi_front, 0),
            "arb_roll_stiffness_rear_nmrad":  round(k_arb_phi_rear, 0),
            "arb_only_share_front":           arb_only_share,
        },
        "operating_point": {
            "speed_ms":     speed_ms,
            "speed_kmh":    round(speed_ms * 3.6, 1),
            "lateral_g":    lateral_g_val,
            "q_dynamic_pa": round(q_dyn, 1),
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# Corner Analysis & Setup Comparison Endpoints (Phase 1 Engineering APIs)
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/lapsim/corners")
@router.post("/lap-sim/corners")
async def get_lap_corners(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    gate: Any = Depends(solver_gate),
):
    """Detect and analyze corners on a circuit with entry/apex/exit speeds and braking metrics."""
    from suspensionlab.physics.corner_analysis import analyze_lap_corners, classify_zones

    distances = request_data.get("distances")
    curvatures = request_data.get("curvatures")
    speeds = request_data.get("speeds")
    lat_g = request_data.get("lateral_g")
    long_g = request_data.get("longitudinal_g")
    sectors = request_data.get("sectors")

    if not distances or not curvatures:
        raise HTTPException(400, "Must provide distances and curvatures arrays.")

    # If speeds are not provided, run a quick QSS solve to compute them
    if not speeds or not lat_g or not long_g:
        v_input = None
        if "vehicle" in request_data:
            v_input = VehicleInput(**request_data["vehicle"])
        vehicle = _build_vehicle(v_input)
        segments = parse_track_from_curvature(distances, curvatures, sectors=sectors)
        result = solve_lap(vehicle, segments)
        speeds = result.speeds.tolist()
        lat_g = result.lateral_g.tolist()
        long_g = result.longitudinal_g.tolist()
        dt = np.zeros(len(distances))
        for i in range(1, len(distances)):
            ds = distances[i] - distances[i-1]
            v_avg = max(0.5 * (speeds[i] + speeds[i-1]), 0.1)
            dt[i] = ds / v_avg
    else:
        dt = np.zeros(len(distances))
        for i in range(1, len(distances)):
            ds = distances[i] - distances[i-1]
            v_avg = max(0.5 * (speeds[i] + speeds[i-1]), 0.1)
            dt[i] = ds / v_avg

    dist_arr = np.array(distances)
    curv_arr = np.array(curvatures)
    speed_arr = np.array(speeds)
    lat_g_arr = np.array(lat_g)
    long_g_arr = np.array(long_g)

    corners = analyze_lap_corners(
        dist_arr, speed_arr, curv_arr, lat_g_arr, long_g_arr, dt,
        sectors=np.array(sectors) if sectors else None,
    )
    zones = classify_zones(dist_arr, speed_arr, curv_arr, long_g_arr)

    return {
        "num_corners": len(corners),
        "corners": [c.to_dict() for c in corners],
        "track_zones": zones.tolist(),
    }


@router.post("/lapsim/compare")
@router.post("/lap-sim/compare")
async def compare_lap_setups(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Compare two vehicle setups (A vs B) on the same track with causal delta attribution."""
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
        await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

    from suspensionlab.physics.lap_delta import compute_lap_delta
    from suspensionlab.physics.corner_analysis import analyze_lap_corners

    distances = request_data.get("distances")
    curvatures = request_data.get("curvatures")
    sectors = request_data.get("sectors")
    elevations = request_data.get("elevations")
    bank_angles = request_data.get("bank_angles")

    if not distances or not curvatures:
        raise HTTPException(400, "Must provide distances and curvatures arrays.")

    v_input_a = None
    if "vehicle_a" in request_data:
        v_input_a = VehicleInput(**request_data["vehicle_a"])
    elif "vehicle" in request_data:
        v_input_a = VehicleInput(**request_data["vehicle"])

    v_input_b = None
    if "vehicle_b" in request_data:
        v_input_b = VehicleInput(**request_data["vehicle_b"])
    else:
        raise HTTPException(400, "Must provide vehicle_b configuration for comparison.")

    vehicle_a = _build_vehicle(v_input_a)
    vehicle_b = _build_vehicle(v_input_b)

    segments = parse_track_from_curvature(
        distances, curvatures, elevations=elevations, bank_angles=bank_angles, sectors=sectors
    )

    res_a = solve_lap(vehicle_a, segments)
    res_b = solve_lap(vehicle_b, segments)

    # Compute corners for both
    dt_a = np.zeros(len(distances))
    dt_b = np.zeros(len(distances))
    for i in range(1, len(distances)):
        ds = distances[i] - distances[i-1]
        dt_a[i] = ds / max(0.5 * (res_a.speeds[i] + res_a.speeds[i-1]), 0.1)
        dt_b[i] = ds / max(0.5 * (res_b.speeds[i] + res_b.speeds[i-1]), 0.1)

    corners_a = analyze_lap_corners(
        res_a.distances, res_a.speeds, res_a.curvatures,
        res_a.lateral_g, res_a.longitudinal_g, dt_a,
    )
    corners_b = analyze_lap_corners(
        res_b.distances, res_b.speeds, res_b.curvatures,
        res_b.lateral_g, res_b.longitudinal_g, dt_b,
    )

    report = compute_lap_delta(res_a, res_b, corners_a=corners_a, corners_b=corners_b)

    return {
        "setup_a": {
            "total_time_s": round(res_a.total_time, 4),
            "max_speed_kmh": round(res_a.max_speed_kmh, 1),
            "avg_speed_kmh": round(res_a.avg_speed_kmh, 1),
        },
        "setup_b": {
            "total_time_s": round(res_b.total_time, 4),
            "max_speed_kmh": round(res_b.max_speed_kmh, 1),
            "avg_speed_kmh": round(res_b.avg_speed_kmh, 1),
        },
        "delta_report": report.to_dict(),
    }


@router.post("/lapsim/sweep")
@router.post("/lap-sim/sweep")
async def sweep_setup(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Evaluate parameter sensitivity sweep across a range of candidate values.
    Returns lap times, deltas, sector times, corner speeds, and numerical gradients (dT/dp).
    """
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
        await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

    from suspensionlab.physics.setup_sweep import run_parameter_sweep, SweepParameter

    distances = request_data.get("distances")
    curvatures = request_data.get("curvatures")
    sectors = request_data.get("sectors")
    elevations = request_data.get("elevations")
    bank_angles = request_data.get("bank_angles")

    parameter = request_data.get("parameter")
    values = request_data.get("values")
    baseline_value = request_data.get("baseline_value")
    ggv_resolution = request_data.get("ggv_resolution", [15, 11])

    if not distances or not curvatures:
        raise HTTPException(400, "Must provide distances and curvatures arrays.")
    if len(distances) > 10_000:
        raise HTTPException(422, "Track exceeds 10,000 points.")
    if not parameter or values is None:
        raise HTTPException(400, "Must provide 'parameter' and 'values' for sweep.")
    if len(values) > 50:
        raise HTTPException(422, "Parameter sweep supports a maximum of 50 values.")

    v_input = None
    if "vehicle" in request_data:
        v_input = VehicleInput(**request_data["vehicle"])
    baseline_vehicle = _build_vehicle(v_input)

    track = parse_track_from_curvature(
        distances, curvatures, elevations=elevations, bank_angles=bank_angles, sectors=sectors
    )

    try:
        sweep_result = run_parameter_sweep(
            baseline_vehicle=baseline_vehicle,
            track=track,
            parameter=parameter,
            values=values,
            baseline_val=baseline_value,
            ggv_resolution=tuple(ggv_resolution),
        )
        return sweep_result.to_dict()
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logging.getLogger(__name__).exception("Parameter sweep failed")
        raise HTTPException(500, "Parameter sweep failed. See server logs with the request id.")


@router.post("/lapsim/correlate")
@router.post("/lap-sim/correlate")
async def correlate_telemetry(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Correlate simulation output against measured telemetry.
    Supports calculating simulation on the fly or passing precomputed simulation traces.
    """
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="simulate", delta=1)
        await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

    from suspensionlab.physics.telemetry_analysis import compare_sim_vs_measured

    telemetry_data = request_data.get("telemetry")
    if not telemetry_data:
        raise HTTPException(400, "Must provide 'telemetry' dictionary with measured data.")

    distance_step_m = float(request_data.get("distance_step_m", 2.0))
    session_id = str(request_data.get("session_id", "telemetry_session_01"))

    # Determine simulation source
    if "sim_result" in request_data:
        sim_data = request_data["sim_result"]

        class SimResultProxy:
            distances = np.asarray(sim_data.get("distances", []), dtype=float)
            speeds = np.asarray(sim_data.get("speeds", sim_data.get("speeds_ms", [])), dtype=float)
            lateral_g = np.asarray(sim_data.get("lateral_g", []), dtype=float)
            longitudinal_g = np.asarray(sim_data.get("longitudinal_g", []), dtype=float)

        sim_obj = SimResultProxy()
    else:
        distances = request_data.get("distances")
        curvatures = request_data.get("curvatures")
        if not distances or not curvatures:
            raise HTTPException(400, "Must provide either 'sim_result' or 'distances' and 'curvatures' to run simulation.")
        sectors = request_data.get("sectors")
        elevations = request_data.get("elevations")
        bank_angles = request_data.get("bank_angles")

        v_input = None
        if "vehicle" in request_data:
            v_input = VehicleInput(**request_data["vehicle"])
        vehicle = _build_vehicle(v_input)
        track = parse_track_from_curvature(
            distances, curvatures, elevations=elevations, bank_angles=bank_angles, sectors=sectors
        )
        sim_obj = solve_lap(vehicle, track)

    try:
        report = compare_sim_vs_measured(
            sim_obj,
            telemetry_data,
            distance_step_m=distance_step_m,
            session_id=session_id,
        )
        return report.to_dict()
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logging.getLogger(__name__).exception("Telemetry correlation failed")
        raise HTTPException(500, "Telemetry correlation failed. See server logs with the request id.")


@router.post("/lapsim/decision")
@router.post("/lap-sim/decision")
async def race_engineer_decision_endpoint(
    request_data: Dict[str, Any],
    user=Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Synthesizes an evidence-backed race engineering decision answering:
    "Where am I losing lap time, why, what setup change should I test, and what evidence supports that recommendation?"
    """
    if user and getattr(user, "is_trial", False):
        from suspensionlab.backend.services.trial_service import TrialService
        await TrialService.assert_trial_access(db, user, action="decision")
        await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

    from suspensionlab.physics.race_engineer_decision import synthesize_race_engineer_decision

    distances = request_data.get("distances")
    curvatures = request_data.get("curvatures")
    sectors = request_data.get("sectors")
    elevations = request_data.get("elevations")
    bank_angles = request_data.get("bank_angles")

    if not distances or not curvatures:
        raise HTTPException(400, "Must provide distances and curvatures arrays.")

    v_input_a = None
    if "vehicle_a" in request_data:
        v_input_a = VehicleInput(**request_data["vehicle_a"])
    elif "vehicle" in request_data:
        v_input_a = VehicleInput(**request_data["vehicle"])
    baseline_vehicle = _build_vehicle(v_input_a)

    v_input_b = None
    if "vehicle_b" in request_data:
        v_input_b = VehicleInput(**request_data["vehicle_b"])
    else:
        # Default perturbation if no candidate vehicle is given (e.g. baseline test)
        v_input_b = VehicleInput(mass=baseline_vehicle.mass_props.total_mass)
    candidate_vehicle = _build_vehicle(v_input_b)

    track = parse_track_from_curvature(
        distances, curvatures, elevations=elevations, bank_angles=bank_angles, sectors=sectors
    )

    try:
        res_a = solve_lap(baseline_vehicle, track)
        res_b = solve_lap(candidate_vehicle, track)

        decision = synthesize_race_engineer_decision(
            res_a,
            res_b,
            setup_baseline=request_data.get("setup_baseline"),
            setup_candidate=request_data.get("setup_candidate"),
            sensitivities=request_data.get("sensitivities"),
        )
        return decision.to_dict()
    except Exception as e:
        logging.getLogger(__name__).exception("Race engineer decision synthesis failed")
        raise HTTPException(500, "Race engineer decision synthesis failed. See server logs with the request id.")


