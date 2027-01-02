"""ApexSim 2.0 FastAPI router.

Mounted once, at ``/api/v2/apexsim``, by ``suspensionlab.backend.api.main``.
Nothing in v1 imports this module and this module imports no v1 physics.

Endpoints
---------
``POST /simulate``            full run: truth manifest, speed profile, per-corner
                              loads, sectors, damper work-loop data
``POST /compare``             setup A vs setup B with the Difference Ribbon and
                              the deterministic why chain
``POST /sensitivity``         constraint-safe Jacobian and trackside setup card
``POST /tire/parse``          parse a ``.tir`` file and return the curves
``POST /telemetry/diagnose``  distance-aligned residual diagnosis
``GET  /presets``             published vehicles, tires and tracks (no auth)

The compute-heavy endpoints carry the same API-key and rate-limit dependencies
as the v1 simulation routes. ``/presets`` is public on purpose: it is the
catalogue the UI renders before anyone signs in.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from suspensionlab.apexsim.conservation import run_vehicle_damper_pulse_check
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig, LapResult
from suspensionlab.apexsim.model_limits import aero_model_range_report
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import RackSweepKinematics, reference_front_kinematics
from suspensionlab.apexsim.sensitivity import (
    SensitivityAnalyser,
    SetupConstraints,
)
from suspensionlab.apexsim.telemetry_diagnosis import TelemetryError, diagnose, parse_csv
from suspensionlab.apexsim.tire_model import TireModel, reference_tires
from suspensionlab.apexsim.corner_labels import labels_the_run_supports
from suspensionlab.apexsim.track_3d import Track3D, reference_tracks
from suspensionlab.apexsim.truth_registry import (
    AeroMapSpec,
    Provenance,
    Quantity,
    VehicleTruthManifest,
)
from suspensionlab.apexsim.why_chain import WhyChainError, compare_setups
from suspensionlab.backend.security.auth import UserContext, require_plan, verify_api_key
from suspensionlab.backend.core.compute_governance import (
    simulation_quota_admission_sync,
)
from suspensionlab.backend.security.rate_limit import RateLimiter
from suspensionlab.shared.models import PlanTier

router = APIRouter(tags=["ApexSim 2.0"])

_MAX_TELEMETRY_CSV_BYTES = 4 * 1024 * 1024


async def verify_session_or_api_key(
    user: UserContext = Depends(verify_api_key),
) -> UserContext:
    """Accept browser cookie/JWT session auth (sl_token + CSRF), Bearer JWT, or X-API-Key."""
    return user


# SL-02: the compute routes are a Pro capability in the UI, so the server
# enforces it too. GET /presets stays public (it is the catalogue the UI
# renders before anyone signs in).
_COMPUTE_DEPENDENCIES = [
    Depends(verify_session_or_api_key),
    Depends(RateLimiter("rate_limit_simulate")),
    Depends(require_plan(PlanTier.PRO)),
]

# The monthly simulation cap, the same one the v1 solver routes enforce: same table, same
# sentence, same accounting. It applies to the three endpoints that run the engine - /simulate,
# /compare and /sensitivity - and not to /tire/parse or /telemetry/diagnose, which parse a file
# and align a trace and run no solver. Being plan-gated PRO was not the same thing as being
# capped: a PRO account at its monthly limit kept running ApexSim, and the runs were not counted.
#
# It is declared on the SUB-ROUTER rather than on each handler, so a route added to this surface
# later inherits the cap instead of having to remember it, and so the refusal resolves before the
# body is validated rather than after. That ordering is the whole point: a request refused for
# quota must not be parsed, and must not reach the engine.
_compute_router = APIRouter(
    tags=["ApexSim 2.0 compute"],
    dependencies=[*_COMPUTE_DEPENDENCIES, Depends(simulation_quota_admission_sync)],
)

#: The endpoints on this surface that parse or align rather than solve: plan-gated and rate-limited
#: like the rest, and deliberately not charged against the monthly simulation quota.
_parse_router = APIRouter(
    tags=["ApexSim 2.0 parse"],
    dependencies=_COMPUTE_DEPENDENCIES,
)

#: What the capped routes declare, so the refusal is in the contract and not only in the code.
_QUOTA_RESPONSES = {
    402: {
        "description": (
            "Monthly simulation quota reached. Terminal until the plan is upgraded, simulation "
            "credits are bought, or the month rolls over - do not retry it. The body names the "
            "count, the cap, the plan and the month."
        )
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# Request models
# ─────────────────────────────────────────────────────────────────────────────


class QuantityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float
    unit: str
    provenance: str
    source_ref: Optional[str] = None
    uncertainty_abs: Optional[float] = None
    uncertainty_rel: Optional[float] = None


class VehicleIn(BaseModel):
    """Either a published preset id, or a full manifest."""

    model_config = ConfigDict(extra="forbid")

    preset_id: Optional[str] = None
    manifest: Optional[Dict] = None
    # optional caller-supplied ride-height aero map (wave 27); ApexSim ships none
    aero_map: Optional[Dict] = None


class TrackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset_id: Optional[str] = None
    name: Optional[str] = None
    s_m: Optional[List[float]] = None
    x_m: Optional[List[float]] = None
    y_m: Optional[List[float]] = None
    z_m: Optional[List[float]] = None
    grade: Optional[List[float]] = None
    kappa_horiz: Optional[List[float]] = None
    kappa_vert: Optional[List[float]] = None
    banking_rad: Optional[List[float]] = None


class TireIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset_id: Optional[str] = None
    tir_text: Optional[str] = None
    label: Optional[str] = None


class SimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle: VehicleIn
    track: TrackIn = Field(default_factory=TrackIn)
    tire_front: TireIn = Field(default_factory=TireIn)
    tire_rear: TireIn = Field(default_factory=TireIn)
    max_passes: Optional[int] = None


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle: VehicleIn
    track: TrackIn = Field(default_factory=TrackIn)
    tire_front: TireIn = Field(default_factory=TireIn)
    tire_rear: TireIn = Field(default_factory=TireIn)
    setup_a: Dict[str, float] = Field(default_factory=dict)
    setup_b: Dict[str, float] = Field(default_factory=dict)


class ConstraintsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_ground_clearance_m: float
    min_bumpstop_headroom_m: float
    min_understeer_deg_per_g: float


class SensitivityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle: VehicleIn
    track: TrackIn = Field(default_factory=TrackIn)
    tire_front: TireIn = Field(default_factory=TireIn)
    tire_rear: TireIn = Field(default_factory=TireIn)
    constraints: ConstraintsIn
    candidate: Dict[str, float] = Field(default_factory=dict)


class TireParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tir_text: str
    label: Optional[str] = None


class DiagnoseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle: VehicleIn
    track: TrackIn = Field(default_factory=TrackIn)
    tire_front: TireIn = Field(default_factory=TireIn)
    tire_rear: TireIn = Field(default_factory=TireIn)
    telemetry_csv: str
    synthetic: bool = False
    synthetic_source: Optional[str] = None
    offset_m: Optional[float] = None


# ─────────────────────────────────────────────────────────────────────────────
# Resolution helpers
# ─────────────────────────────────────────────────────────────────────────────


def _resolve_vehicle(payload: VehicleIn) -> VehicleTruthManifest:
    manifest = _resolve_base_vehicle(payload)
    if payload.aero_map is not None:
        if manifest.aero_map is not None:
            raise HTTPException(
                status_code=422, detail="supply the aero map once: vehicle.aero_map or inside vehicle.manifest"
            )
        try:
            spec = AeroMapSpec.model_validate(payload.aero_map)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"invalid aero map: {exc}") from None
        manifest = manifest.model_copy(update={"aero_map": spec})
    return manifest


def _resolve_base_vehicle(payload: VehicleIn) -> VehicleTruthManifest:
    if payload.preset_id:
        presets = vehicle_presets()
        if payload.preset_id not in presets:
            raise HTTPException(
                status_code=404,
                detail=f"unknown vehicle preset '{payload.preset_id}'; available: {sorted(presets)}",
            )
        return presets[payload.preset_id]
    if payload.manifest:
        try:
            return VehicleTruthManifest.model_validate(payload.manifest)
        except Exception as exc:  # pydantic validation error -> 422
            raise HTTPException(status_code=422, detail=f"invalid vehicle manifest: {exc}") from None
    raise HTTPException(status_code=422, detail="supply vehicle.preset_id or vehicle.manifest")


def _resolve_tire(payload: TireIn, fallback_id: str) -> TireModel:
    tires = reference_tires()
    if payload.tir_text:
        try:
            return TireModel.from_tir(
                payload.tir_text,
                tire_id=payload.label or "uploaded-tir",
                label=payload.label or "uploaded .tir",
                source_ref="uploaded .tir file",
            )
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"could not parse .tir: {exc}") from None
    tire_id = payload.preset_id or fallback_id
    if tire_id not in tires:
        raise HTTPException(
            status_code=404,
            detail=f"unknown tire '{tire_id}'; available: {sorted(tires)}",
        )
    return tires[tire_id]


def _resolve_track(payload: TrackIn) -> Track3D:
    tracks = reference_tracks()
    if payload.preset_id:
        if payload.preset_id not in tracks:
            raise HTTPException(
                status_code=404,
                detail=f"unknown track '{payload.preset_id}'; available: {sorted(tracks)}",
            )
        return tracks[payload.preset_id]
    if payload.s_m and payload.x_m and payload.y_m and payload.z_m and payload.kappa_horiz and payload.kappa_vert:
        try:
            return Track3D.from_channels(
                name=payload.name or "uploaded track",
                s=payload.s_m,
                x=payload.x_m,
                y=payload.y_m,
                z=payload.z_m,
                grade=payload.grade if payload.grade else _derive_grade(payload.s_m, payload.z_m),
                kappa_horiz=payload.kappa_horiz,
                kappa_vert=payload.kappa_vert,
                banking=payload.banking_rad,
                source_ref="uploaded track channels",
            )
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"invalid track: {exc}") from None
    return tracks["ref-elevation-circuit"]


def _derive_grade(s_m: List[float], z_m: List[float]) -> List[float]:
    n = len(s_m)
    if n != len(z_m) or n < 8:
        raise HTTPException(status_code=422, detail="track channels must have equal length")
    ds = s_m[1] - s_m[0]
    grade = []
    for i in range(n):
        prev = z_m[(i - 1) % n]
        nxt = z_m[(i + 1) % n]
        grade.append((nxt - prev) / (2.0 * ds))
    return grade


def _build_engine(
    manifest: VehicleTruthManifest,
    track: Track3D,
    tire_front: TireModel,
    tire_rear: TireModel,
    max_passes: Optional[int] = None,
) -> ApexLapEngine:
    rack: RackSweepKinematics = reference_front_kinematics()
    config = LapConfig(max_passes=max_passes) if max_passes else LapConfig()
    return ApexLapEngine(track, tire_front, tire_rear, rack, config)


def _override_note(base: Quantity) -> str:
    """Say what an override replaced, so the run records both numbers."""
    was = f"{base.value:g} {base.unit} ({base.provenance.value}"
    if base.source_ref:
        was += f": {base.source_ref}"
    return f"typed for this run, replacing {was})"


def _apply_overrides(manifest: VehicleTruthManifest, overrides: Dict[str, float]) -> VehicleTruthManifest:
    if not overrides:
        return manifest
    result = manifest
    for name, value in overrides.items():
        base = manifest.quantities.get(name)
        if base is None:
            raise HTTPException(
                status_code=422,
                detail=f"override '{name}' is not a quantity in this manifest",
            )
        # A number the engineer typed for this run is a user input, not whatever the
        # manifest's value happened to be. Keeping the base provenance let an override
        # inherit a published citation for a number the document does not contain.
        result = result.with_overrides(
            {
                name: Quantity(
                    value=float(value),
                    unit=base.unit,
                    provenance=Provenance.USER_INPUT,
                    source_ref=_override_note(base),
                    uncertainty_abs=base.uncertainty_abs,
                    uncertainty_rel=base.uncertainty_rel,
                )
            }
        )
    return result


def _run_payload(
    result: LapResult,
    manifest: VehicleTruthManifest,
    track: Track3D,
    tire_front: TireModel,
    tire_rear: TireModel,
) -> dict:
    validation = manifest.validate_manifest()
    track_dict = track.to_dict(max_profile_nodes=400)
    # A label prints only where this run actually slows down for it. The reference tracks place their
    # labels at declared lap fractions rather than at derived corner positions, so without this a label
    # can name a corner the run does not have - see apexsim/corner_labels.py for the measured case.
    labels_kept, _labels_dropped = labels_the_run_supports(
        track_dict["corner_labels"], result.track_s_m, result.speed_profile
    )
    return {
        "run": result.to_contract_dict(),
        "aero_model_range": aero_model_range_report(result, manifest),
        # What the drive layout changes and what it must not: reported with every run so no page
        # can return a drive-dependent number without saying which axle drove the car.
        "drive": manifest.drive_basis(),
        "truth_manifest": {
            "vehicle": manifest.to_dict(),
            "validation": validation.to_dict(),
        },
        "track": {
            "name": track.name,
            "provenance": track.provenance.value,
            "survey_status": track.survey_status,
            "source_ref": track.source_ref,
            "length_m": track.length_m,
            "sector_splits": track_dict["sector_splits"],
            "corner_labels": labels_kept,
            "s_m": track_dict["profile"]["s_m"],
            "x_m": track_dict["profile"]["x_m"],
            "y_m": track_dict["profile"]["y_m"],
            "z_m": track_dict["profile"]["z_m"],
            "kappa_vert": track_dict["profile"]["kappa_vert"],
        },
        "tires": {"front": tire_front.to_dict(), "rear": tire_rear.to_dict()},
    }


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/presets")
def get_presets() -> dict:
    """Published vehicles, tires and tracks, with provenance. Public by design."""
    vehicles = vehicle_presets()
    tires = reference_tires()
    tracks = reference_tracks()
    return {
        "vehicles": [
            {
                "vehicle_id": manifest.vehicle_id,
                "label": manifest.label,
                "validation": manifest.validate_manifest().to_dict(),
                "manifest": manifest.to_dict(),
            }
            for manifest in vehicles.values()
        ],
        "tires": [tire.to_dict() for tire in tires.values()],
        "tracks": [
            {**track.to_dict(max_profile_nodes=400), "track_id": tid}
            for tid, track in tracks.items()
        ],
    }


@_compute_router.post("/simulate", responses=_QUOTA_RESPONSES)
def simulate(payload: SimulateRequest) -> dict:
    manifest = _resolve_vehicle(payload.vehicle)
    track = _resolve_track(payload.track)
    tire_front = _resolve_tire(payload.tire_front, manifest.tire_front_id)
    tire_rear = _resolve_tire(payload.tire_rear, manifest.tire_rear_id)
    engine = _build_engine(manifest, track, tire_front, tire_rear, payload.max_passes)
    try:
        result = engine.solve(manifest)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"simulation failed: {exc}") from None
    payload_out = _run_payload(result, manifest, track, tire_front, tire_rear)
    payload_out["ggv_envelope"] = engine.compute_ggv_envelope(manifest)
    payload_out["damper_work_loop"] = _damper_work_loop(result, manifest, track)
    payload_out["conservation"] = run_vehicle_damper_pulse_check(manifest)
    payload_out["conservation_note"] = (
        "time-domain heave/damper impulse check parameterized by the active vehicle's corner "
        "mass, spring rates, and damper coefficients (scope: TIME_DOMAIN_DAMPER_PULSE_CHECK)"
    )
    return payload_out


def _damper_work_loop(result: LapResult, manifest: VehicleTruthManifest, track: Track3D) -> dict:
    """Per-corner damper velocity, force and work from the solved travel history."""
    speed = np.asarray(result.speed_profile, dtype=float)
    if not np.all(np.isfinite(speed)) or np.any(speed <= 0.0):
        return {"available": False, "reason": "the speed profile is not usable"}
    steps = track.ds / speed
    node_times = np.concatenate([[0.0], np.cumsum(steps)[:-1]])
    lap_time = float(np.sum(steps))
    loops = {}
    for k, corner in enumerate(("FL", "FR", "RL", "RR")):
        travel = np.asarray(result.ride_heights[k], dtype=float)
        if travel.size != node_times.size:
            return {
                "available": False,
                "reason": "the travel history does not match the speed profile length",
            }
        # close the loop so the work integral covers a full lap, not an open trace
        closed_travel = np.append(travel, travel[0])
        closed_times = np.append(node_times, lap_time)
        travel = closed_travel
        times = closed_times
        velocity = np.gradient(travel, times)
        bump = manifest.value("damper_bump_front_n_s_per_m") if k < 2 else manifest.value(
            "damper_bump_rear_n_s_per_m"
        )
        rebound = manifest.value("damper_rebound_front_n_s_per_m") if k < 2 else manifest.value(
            "damper_rebound_rear_n_s_per_m"
        )
        force = np.where(velocity >= 0.0, -bump * velocity, -rebound * velocity)
        power = force * velocity
        loops[corner] = {
            "velocity_m_per_s": velocity.tolist(),
            "force_n": force.tolist(),
            "work_j": float(np.sum(0.5 * (power[1:] + power[:-1]) * np.diff(times))),
            "bump_work_j": float(np.sum(0.5 * (np.where(velocity > 0.0, power, 0.0)[1:] + np.where(velocity > 0.0, power, 0.0)[:-1]) * np.diff(times))),
            "rebound_work_j": float(np.sum(0.5 * (np.where(velocity < 0.0, power, 0.0)[1:] + np.where(velocity < 0.0, power, 0.0)[:-1]) * np.diff(times))),
            "peak_velocity_m_per_s": float(np.max(np.abs(velocity))),
            "peak_force_n": float(np.max(np.abs(force))),
        }
    return {"available": True, "corners": loops}


@_compute_router.post("/compare", responses=_QUOTA_RESPONSES)
def compare(payload: CompareRequest) -> dict:
    manifest = _resolve_vehicle(payload.vehicle)
    track = _resolve_track(payload.track)
    tire_front = _resolve_tire(payload.tire_front, manifest.tire_front_id)
    tire_rear = _resolve_tire(payload.tire_rear, manifest.tire_rear_id)
    engine = _build_engine(manifest, track, tire_front, tire_rear)
    setup_a = _apply_overrides(manifest, payload.setup_a)
    setup_b = _apply_overrides(manifest, payload.setup_b)
    try:
        result = compare_setups(engine, setup_a, setup_b)
    except WhyChainError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return result.to_dict()


@_compute_router.post("/sensitivity", responses=_QUOTA_RESPONSES)
def sensitivity(payload: SensitivityRequest) -> dict:
    manifest = _resolve_vehicle(payload.vehicle)
    track = _resolve_track(payload.track)
    tire_front = _resolve_tire(payload.tire_front, manifest.tire_front_id)
    tire_rear = _resolve_tire(payload.tire_rear, manifest.tire_rear_id)
    engine = _build_engine(manifest, track, tire_front, tire_rear)
    try:
        constraints = SetupConstraints(
            min_ground_clearance_m=payload.constraints.min_ground_clearance_m,
            min_bumpstop_headroom_m=payload.constraints.min_bumpstop_headroom_m,
            min_understeer_deg_per_g=payload.constraints.min_understeer_deg_per_g,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    analyser = SensitivityAnalyser(engine, constraints)
    try:
        result = analyser.analyse(manifest)
        payload_out = result.to_dict()
        if payload.candidate:
            verdict = analyser.evaluate_candidate(manifest, payload.candidate, label="requested adjustment")
            payload_out["candidate"] = verdict.to_dict()
        else:
            payload_out["candidate"] = None
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"sensitivity failed: {exc}") from None
    return payload_out


@_parse_router.post("/tire/parse")
def tire_parse(payload: TireParseRequest) -> dict:
    try:
        tire = TireModel.from_tir(
            payload.tir_text,
            tire_id=payload.label or "uploaded-tir",
            label=payload.label or "uploaded .tir",
            source_ref="uploaded .tir file",
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"could not parse .tir: {exc}") from None

    loads = [0.5 * tire.fz0, tire.fz0, 1.5 * tire.fz0]
    curves = []
    for load in loads:
        alphas = [i * 0.01 for i in range(-30, 31)]
        curves.append(
            {
                "fz_n": load,
                "alpha_rad": alphas,
                "fy_n": [tire.lateral_force(a, load) for a in alphas],
                "cornering_stiffness_n_per_rad": tire.cornering_stiffness(load),
                "load_sensitivity_per_n": tire.load_sensitivity(load),
                "friction_ellipse_n": tire.friction_ellipse(load),
            }
        )
    return {
        "tire": tire.to_dict(),
        "curves": curves,
        "peak_lateral_n_by_load": {
            f"{load:.1f}": tire.lateral_capacity(load) for load in loads
        },
    }


@_parse_router.post("/telemetry/diagnose")
def telemetry_diagnose(payload: DiagnoseRequest) -> dict:
    csv_bytes = len(payload.telemetry_csv.encode("utf-8"))
    if csv_bytes > _MAX_TELEMETRY_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"telemetry CSV payload ({csv_bytes} bytes) exceeds the 4 MB "
                f"({_MAX_TELEMETRY_CSV_BYTES} bytes) serverless body limit"
            ),
        )
    manifest = _resolve_vehicle(payload.vehicle)
    track = _resolve_track(payload.track)
    tire_front = _resolve_tire(payload.tire_front, manifest.tire_front_id)
    tire_rear = _resolve_tire(payload.tire_rear, manifest.tire_rear_id)
    engine = _build_engine(manifest, track, tire_front, tire_rear)
    result = engine.solve(manifest)
    try:
        trace = parse_csv(
            payload.telemetry_csv,
            source="api",
            synthetic=payload.synthetic,
            synthetic_source=payload.synthetic_source,
        )
        diagnosis = diagnose(result, trace, track, offset_m=payload.offset_m)
    except TelemetryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return diagnosis.to_dict()


router.include_router(_compute_router)
router.include_router(_parse_router)
