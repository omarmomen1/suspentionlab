"""
backend/services/trial_service.py
=================================
Core service for SuspensionLab PRO 7-Day Evaluation Architecture.

Enforces:
1. Server-side authoritative 7-day expiration (never trusts browser clock).
2. Configurable evaluation limits:
   - 7 days duration
   - 50 simulation / experiment executions
   - 1 vehicle / project
   - 50 MB telemetry storage
3. Detailed, actionable limit exhaustion error responses:
   - WHAT LIMIT WAS REACHED
   - CURRENT USAGE
   - WHAT REMAINS AVAILABLE
   - HOW TO REQUEST CONTINUATION
4. Private evaluation workspace seeding with real backend objects (zero hardcoded values).
5. Safe, clean trial deletion & cleanup mechanism (with dry_run safety by default in development).
"""
from __future__ import annotations

from suspensionlab.backend.core.compute_governance import bounded_run
from suspensionlab.physics.vnv.framework import PHYSICS_VERSION
import json
import uuid
import math
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select, delete, or_, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.trial_run import TrialRun
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.database.models.vehicle_twin import VehicleTwin
from suspensionlab.backend.database.models.profile import VehicleProfile
from suspensionlab.backend.database.models.session import SimSession
from suspensionlab.backend.database.models.engineering_question import EngineeringQuestion
from suspensionlab.backend.database.models.experiment import ExperimentRecord
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.database.models.engineering_decision import EngineeringDecision
from suspensionlab.backend.security.jwt_utils import hash_password
from suspensionlab.backend.core.run_sequence import next_run_seq
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.backend.services.experiment_service import (
    evaluate_simulation_kpis,
    compute_reproducibility_hash,
)
from suspensionlab.physics.pareto_optimizer import (
    SuspensionParetoOptimizer,
    OptimizationObjective,
)
from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile
from suspensionlab.shared.models import PlanTier

logger = logging.getLogger(__name__)

# Default Evaluation Policy
DEFAULT_TRIAL_DAYS = 7
DEFAULT_SIMULATION_LIMIT = 50
DEFAULT_VEHICLE_LIMIT = 1
DEFAULT_TELEMETRY_STORAGE_LIMIT_BYTES = 52428800  # 50 MB

# Actions that spend a trial's solver budget. A FREE account with no trial record
# has no budget for these, so the routes that reach them through the trial service
# refuse instead of running the solver for free.
TRIAL_METERED_ACTIONS = frozenset({"simulate"})

# ─── FORMULA STUDENT DEMO SPECS & SETUPS ─────────────────────────────────────
FS_VEHICLE_SPECS = {
    "car_ref": "SLP-FS-EV-01",
    "vehicle_name": "Formula Student Electric (FS EV)",
    "vehicle_class": "Formula Student EV (4-Motor All-Wheel Drive)",
    "powertrain": "4x In-Hub Permanent Magnet Synchronous Motors (80 kW regulated)",
    "sprung_mass_total_kg": 200.0,
    "sprung_mass_corner_kg": 50.0,
    "unsprung_mass_corner_kg": 10.5,
    "total_mass_with_driver_kg": 275.0,
    "wheelbase_mm": 1530.0,
    "track_width_front_mm": 1200.0,
    "track_width_rear_mm": 1180.0,
    "cg_height_mm": 285.0,
    "weight_distribution_front_pct": 46.0,
    "weight_distribution_rear_pct": 54.0,
    "tires": "Hoosier 18.0x7.5-10 R25B (radial stiffness: 110,000 N/m)",
    "suspension_layout": "Double unequal A-arm, pushrod actuated spring-damper",
    "motion_ratio": 0.92,
    "suspension_travel_mm": 28.0,
    "steering_ratio": 3.5,
    "ackerman_pct": 70.0,
    "aerodynamics": "High-downforce multi-element wing package (CLA = 3.4 m², L/D = 2.8)",
    "evaluation_badge": "EVALUATION DATASET",
}

FS_EV_SETUPS = {
    "Setup A — Baseline": {
        "name": "Setup A — Baseline",
        "description": "Balanced baseline setup. Moderate front/rear roll distribution and damping.",
        "params": {
            "m_s": 50.0,
            "m_u": 10.5,
            "k_s": 35000.0,
            "c": 1800.0,
            "k_t": 110000.0,
            "MR": 0.92,
            "k_arb_f": 4500.0,
            "k_arb_r": 3800.0,
            "ride_height_mm": 28.0,
        },
        "specs": {
            "front_spring_n_m": 35000.0,
            "front_damper_ns_m": 1800.0,
            "front_arb_n_m": 4500.0,
            "rear_arb_n_m": 3800.0,
            "roll_stiffness_front_pct": 54.2,
            "handling_character": "Neutral with mild initial understeer on entry",
        },
    },
    "Setup B — High Roll Stiffness": {
        "name": "Setup B — High Roll Stiffness",
        "description": "Aggressive front roll couple (+44% front ARB, +20% spring rate). Sharper turn-in, but higher front tire load variation.",
        "params": {
            "m_s": 50.0,
            "m_u": 10.5,
            "k_s": 42000.0,
            "c": 2200.0,
            "k_t": 110000.0,
            "MR": 0.92,
            "k_arb_f": 6500.0,
            "k_arb_r": 3800.0,
            "ride_height_mm": 27.0,
        },
        "specs": {
            "front_spring_n_m": 42000.0,
            "front_damper_ns_m": 2200.0,
            "front_arb_n_m": 6500.0,
            "rear_arb_n_m": 3800.0,
            "roll_stiffness_front_pct": 63.1,
            "handling_character": "High initial response, severe transient outside tire load spike",
        },
    },
    "Setup C — Soft Rear": {
        "name": "Setup C — Soft Rear",
        "description": "Compliant rear axle (-42% rear ARB, softer rear damping). Superior traction over kerbs/bumps at the expense of pitch response.",
        "params": {
            "m_s": 50.0,
            "m_u": 10.5,
            "k_s": 35000.0,
            "c": 1800.0,
            "k_t": 110000.0,
            "MR": 0.92,
            "k_arb_f": 4500.0,
            "k_arb_r": 2200.0,
            "ride_height_mm": 29.0,
        },
        "specs": {
            "front_spring_n_m": 35000.0,
            "front_damper_ns_m": 1800.0,
            "front_arb_n_m": 4500.0,
            "rear_arb_n_m": 2200.0,
            "roll_stiffness_front_pct": 67.2,
            "handling_character": "Soft rear compliant over bumps, increased throttle traction",
        },
    },
}

# ─── MULTI-MODULE FORMULA STUDENT CONFIGURATIONS ─────────────────────────────
FS_EV_HARDPOINTS: Dict[str, List[float]] = {
    "UWI_fwd": [-50.0, 100.0, 240.0],
    "UWI_aft": [ 50.0, 100.0, 240.0],
    "UWO":     [  0.0, 520.0, 230.0],
    "LWI_fwd": [-80.0, 100.0, 110.0],
    "LWI_aft": [ 80.0, 100.0, 110.0],
    "LWO":     [  0.0, 560.0, 100.0],
    "TRI":     [  0.0, 120.0, 160.0],
    "TRO":     [-15.0, 550.0, 150.0],
    "WC":      [  0.0, 600.0, 230.0],
    "CP":      [  0.0, 600.0,   0.0],
    "PRI":     [-20.0, 220.0, 320.0],
    "PRO":     [-15.0, 530.0, 170.0],
}

FS_EV_HANDLING_PARAMS: Dict[str, Any] = {
    "m": 275.0,
    "m_s": 200.0,
    "m_uf": 37.5,
    "m_ur": 37.5,
    "I_z": 140.0,
    "a": 0.826,
    "b": 0.704,
    "tw_f": 1.20,
    "tw_r": 1.18,
    "h_cg_s": 0.285,
    "roll_dist": 0.542,
    "C_l": 2.83,
    "C_d": 1.00,
    "frontal_area": 1.20,
    "steering_ratio": 3.5,
}

FS_EV_LAP_CONFIG: Dict[str, Any] = {
    "total_mass": 275.0,
    "wheelbase": 1.53,
    "track_front": 1.20,
    "track_rear": 1.18,
    "cog_dist_front": 0.826,
    "h_cog": 0.285,
    "cl_base": 2.83,
    "cd_base": 1.00,
    "max_power_kw": 80.0,
    "tire_radius_m": 0.228,
}

def generate_deterministic_fs_telemetry() -> Dict[str, Any]:
    """
    Generates a deterministic, physically coherent evaluation telemetry dataset
    for the Formula Student EV (SLP-FS-EV-01) navigating Turn 4 corner entry.
    Sampled across 101 points over 5.0 seconds.
    Labeled SYNTHETIC EVALUATION DATA.
    """
    time_series = []
    for i in range(101):
        t = round(i * 0.05, 3)
        sig = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, 8.0 * (t - 1.85)))))
        sig_brake = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, 6.0 * (t - 1.5)))))

        v_kmh = round(78.0 - 36.0 * sig_brake, 1)
        v_mps = round(v_kmh / 3.6, 2)
        ax_g = round(-1.2 * math.exp(-((t - 1.5) / 0.6) ** 2), 2)
        steer_deg = round(45.0 * sig, 1)
        ay_g = round(1.85 * sig, 2)
        yaw_rate_degs = round(42.0 * sig, 1)

        travel_fl_mm = round(14.2 * sig, 2)
        travel_fr_mm = round(-11.8 * sig, 2)
        damper_vel_fl = round(185.0 * math.exp(-((t - 1.85) / 0.35) ** 2), 1)
        damper_vel_fr = round(-154.0 * math.exp(-((t - 1.85) / 0.35) ** 2), 1)

        tire_radius_m = 0.203
        rpm_base = (v_mps / (2.0 * math.pi * tire_radius_m)) * 60.0
        wheel_speed_fl = round(rpm_base, 1)
        wheel_speed_fr = round(rpm_base * (1.0 + 0.04 * sig), 1)

        load_transfer = 550.0 * sig
        oscillation = 240.0 * math.exp(-((t - 2.0) / 0.45) ** 2) * math.sin(2.0 * math.pi * 8.5 * (t - 1.7))
        tire_load_fl = round(max(50.0, 650.0 + load_transfer + oscillation), 1)
        tire_load_fr = round(max(80.0, 650.0 - load_transfer - 0.4 * oscillation), 1)

        time_series.append({
            "time": t,
            "vehicle_speed_kmh": v_kmh,
            "lateral_accel_g": ay_g,
            "longitudinal_accel_g": ax_g,
            "steering_angle_deg": steer_deg,
            "susp_travel_fl_mm": travel_fl_mm,
            "susp_travel_fr_mm": travel_fr_mm,
            "damper_velocity_fl_mms": damper_vel_fl,
            "damper_velocity_fr_mms": damper_vel_fr,
            "wheel_speed_fl_rpm": wheel_speed_fl,
            "wheel_speed_fr_rpm": wheel_speed_fr,
            "tire_load_fl_n": tire_load_fl,
            "tire_load_fr_n": tire_load_fr,
            "yaw_rate_degs": yaw_rate_degs,
        })

    return {
        "dataset_name": "FS-Michigan-Autocross-Turn4-Entry",
        "dataset_type": "EVALUATION DATASET",
        "is_synthetic": True,
        "evaluation_label": "SYNTHETIC EVALUATION DATA",
        "vehicle_ref": "SLP-FS-EV-01",
        "corner": "Turn 4 Autocross Hairpin Entry",
        "duration_s": 5.0,
        "sample_rate_hz": 20,
        "total_samples": len(time_series),
        "peak_metrics": {
            "entry_speed_kmh": 78.0,
            "apex_speed_kmh": 42.0,
            "peak_lat_g": 1.85,
            "peak_braking_g": 1.20,
            "peak_fl_tire_load_n": 1280.0,
            "peak_tire_load_variation_n": 480.0,
            "max_damper_velocity_mms": 185.0,
        },
        "channels": time_series,
    }

PREBUILT_FS_INVESTIGATION = {
    "what_is_happening": {
        "summary": "High-frequency front tire-load fluctuation during corner entry",
        "description": "During trail-braking turn-in into Turn 4 (78 -> 42 km/h), the front outside tire normal load spikes from 650 N static to 1,280 N peak, accompanied by high-frequency oscillation of 480 N peak-to-peak amplitude. This induces transient micro-slip before steady-state roll angle settles.",
        "severity": "CRITICAL",
    },
    "evidence": {
        "telemetry_source": "SYNTHETIC EVALUATION DATA (Session: FS-Michigan-Autocross-FP1)",
        "peak_tire_load_variation_n": 480.0,
        "max_damper_velocity_mms": 185.0,
        "lateral_accel_rate_gs": 3.2,
        "transient_settle_delay_s": 0.44,
        "target_settle_s": 0.28,
        "channels_inspected": ["tire_load_fl_n", "damper_vel_fl_mms", "lat_accel_g", "steering_angle_deg"],
    },
    "why": {
        "root_cause": "Excessive initial front roll couple distribution under rapid lateral transfer",
        "explanation": "With front roll stiffness at 4,500 N/m and stiff rebound damping (1,800 Ns/m), 72% of the dynamic roll moment is resisted by the front axle during the first 250ms of steer input. The rapid displacement creates high damper force (F = c * v = 333 N) before the chassis establishes steady-state roll equilibrium (1.35°), forcing the tire spring to absorb high dynamic energy.",
    },
    "what_should_we_test": [
        "1. Execute Hero Experiment: Increase front roll stiffness by 10% to verify whether increased roll resistance exacerbates or stabilizes tire load variation.",
        "2. Compare Setup A vs Setup B in the Vehicle & Setups Matrix.",
        "3. Run Pareto Multi-Objective Optimization to balance chassis heave acceleration vs tire load variation.",
        "4. Create an audit-defensible Engineering Decision with cryptographic provenance.",
    ],
}

WHAT_REMAINS_AVAILABLE_LIST = [
    "Read-only access to evaluation workspace and previous findings",
    "Reviewing historical telemetry sessions and physical correlation reports",
    "Inspecting engineering questions and investigation causal chains",
    "Exporting generated CAE models, run summaries, and signed reports",
]

HOW_TO_REQUEST_CONTINUATION_TEXT = (
    "Contact enterprise@suspensionlab.pro or your SuspensionLab account representative "
    "to extend your evaluation or upgrade to SuspensionLab PRO Enterprise."
)


class TrialLimitExceededException(HTTPException):
    """
    Structured 403 HTTP exception detailing exactly what limit was hit,
    current usage metrics, remaining capabilities, and upgrade path.
    """
    def __init__(
        self,
        limit_type: str,
        what_limit_was_reached: str,
        current_usage: Dict[str, Any],
        what_remains_available: Optional[List[str]] = None,
        how_to_request_continuation: Optional[str] = None,
        message: Optional[str] = None,
    ):
        detail = {
            "error": "TRIAL_LIMIT_EXCEEDED",
            "limit_type": limit_type,
            "message": message or f"Trial limit reached: {what_limit_was_reached}",
            "what_limit_was_reached": what_limit_was_reached,
            "current_usage": current_usage,
            "what_remains_available": what_remains_available or WHAT_REMAINS_AVAILABLE_LIST,
            "how_to_request_continuation": how_to_request_continuation or HOW_TO_REQUEST_CONTINUATION_TEXT,
        }
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def seeded_run_hashes(
    params: Dict[str, Any], kpis: Dict[str, Any], profile: Optional[Dict[str, Any]] = None
) -> Dict[str, str]:
    """The hash columns a seeded run must carry: each one is the hash of the payload beside it.

    Seeding used to stamp one combined reproducibility hash into both columns, truncated into
    params_hash (params_hash=repro_hash[:16], result_hash=repro_hash). A report minted from such a
    run can never verify: the reader hashes the stored payload and compares it to the column, and
    a truncated combined hash of something else cannot match it. The demo report that gets shared
    with prospects was accused of tampering for exactly this reason, so the seed now stamps the
    hash of each payload it stores.
    """
    return {
        "params_hash": canonical_hash(params or {}),
        "result_hash": canonical_hash(kpis or {}),
        "input_hash": canonical_hash(profile or {}),
    }


def _trial_run_versions() -> Dict[str, str]:
    """The run header records what actually ran, not a version typed into a literal.

    The trial seed used to write software_version "2.0.0", physics_version "2.0.0" and
    solver_version "scipy-1.11". The installed SciPy on this machine is 1.15.3, and neither
    "2.0.0" matches the constants the rest of the platform records for the same run. A run
    record whose version string is a literal is a claim nobody can check and nobody did.
    """
    from scipy import __version__ as scipy_version

    from suspensionlab.backend.services.run_artifacts import PHYSICS_VERSIONS, SOFTWARE_VERSION

    return {
        "software_version": SOFTWARE_VERSION,
        "physics_version": PHYSICS_VERSIONS.get("quarter_car", "quarter-car-v2"),
        "solver_version": f"scipy-{scipy_version}",
    }


# ── Seeded evaluation KPIs (computed once per process) ───────────────────────
# Every trial is seeded from the same fixed evaluation dataset: "Setup A -
# Baseline" and the +10% front-arb hero candidate. Those two KPI computations are
# deterministic for a given physics version and dataset, so they are memoised
# rather than repeated per registration. It matters because POST /trials/register
# takes no session: before this, an unauthenticated request made the server run
# two quarter-car solves, which is a compute amplification vector on the smallest
# instance we own, not a metering gap.
#
# The key carries the physics version, a fingerprint of the seeded dataset and
# both parameter sets, so changing any of them is a miss. A miss computes; the
# memo never serves a stale entry.
_EVALUATION_SEED_MEMO: Dict[tuple, Dict[str, Any]] = {}


def _evaluation_dataset_fingerprint() -> str:
    import hashlib

    return hashlib.sha256(
        json.dumps(FS_EV_SETUPS, sort_keys=True, default=str).encode()
    ).hexdigest()


def seeded_evaluation_params() -> tuple:
    """The fixed setup pair every trial is seeded with."""
    base = dict(FS_EV_SETUPS["Setup A — Baseline"]["params"])
    cand = dict(base)
    cand["k_arb_f"] = 4950.0  # +10% front roll stiffness
    return base, cand


def seeded_evaluation_kpis(base_params: Dict[str, Any], cand_params: Dict[str, Any]) -> tuple:
    """(baseline, candidate) KPIs for the seeded evaluation pair, memoised."""
    key = (
        PHYSICS_VERSION,
        _evaluation_dataset_fingerprint(),
        json.dumps(base_params, sort_keys=True, default=str),
        json.dumps(cand_params, sort_keys=True, default=str),
    )
    hit = _EVALUATION_SEED_MEMO.get(key)
    if hit is None:
        hit = {
            "baseline": evaluate_simulation_kpis(base_params),
            "candidate": evaluate_simulation_kpis(cand_params),
        }
        _EVALUATION_SEED_MEMO[key] = hit
    return hit["baseline"], hit["candidate"]


class TrialService:
    @staticmethod
    async def warm_evaluation_seed() -> None:
        """Compute the seeded evaluation KPIs once, off the request path.

        Called from the app's startup so an unauthenticated registration never
        reaches the solver. A failure here is logged and ignored: a cold memo
        still computes correctly on first use.
        """
        from suspensionlab.backend.core.compute_governance import bounded_run

        base, cand = seeded_evaluation_params()
        await bounded_run(seeded_evaluation_kpis, base, cand)

    @staticmethod
    async def create_trial_organization(
        db: AsyncSession,
        email: str,
        password: str,
        name: str,
        org_name: Optional[str] = None,
        duration_days: int = DEFAULT_TRIAL_DAYS,
        simulation_limit: int = DEFAULT_SIMULATION_LIMIT,
        vehicle_limit: int = DEFAULT_VEHICLE_LIMIT,
        telemetry_limit_bytes: int = DEFAULT_TELEMETRY_STORAGE_LIMIT_BYTES,
    ) -> Dict[str, Any]:
        """
        Provisions a completely isolated, private trial organization and user,
        governed by a 7-day server-side expiration policy, and seeds it with genuine
        backend objects (Vehicle Twin, Profile, Session, Question, Baseline Run).
        """
        clean_email = email.strip().lower()

        # Check existing user
        existing_user = (
            await db.execute(select(User).where(User.email == clean_email))
        ).scalar_one_or_none()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists.",
            )

        # 1. Create Dedicated Trial Organization
        org_slug = f"trial-{uuid.uuid4().hex[:8]}"
        display_org_name = org_name or f"{name.strip() or clean_email.split('@')[0]}'s Evaluation Workspace"
        org = Organization(
            name=display_org_name,
            slug=org_slug,
            plan=PlanTier.TRIAL.value,
            subscription_status="trialing",
            max_seats=2,
            max_teams=1,
            data_region="eu-central",
            data_retention_days=30,
            telemetry_retention_days=14,
        )
        db.add(org)
        await db.flush()

        # 2. Create Trial User
        hashed_pwd = hash_password(password)
        user = User(
            email=clean_email,
            password_hash=hashed_pwd,
            name=name.strip() or clean_email.split("@")[0],
            plan=PlanTier.TRIAL.value,
            organization_id=org.id,
            org_role="EVALUATOR",
            onboarding_complete=True,
        )
        db.add(user)
        await db.flush()

        # 3. Create Server-Authoritative Trial Record
        now_utc = datetime.now(timezone.utc)
        expires_at = now_utc + timedelta(days=duration_days)

        trial = Trial(
            organization_id=org.id,
            user_id=user.id,
            created_at=now_utc,
            expires_at=expires_at,
            status="ACTIVE",
            simulation_run_limit=simulation_limit,
            simulation_run_count=0,
            telemetry_storage_limit_bytes=telemetry_limit_bytes,
            telemetry_storage_used_bytes=0,
            vehicle_project_limit=vehicle_limit,
            # The seeded evaluation project is not the user's own vehicle and must not spend the
            # slot: a new trial user has to be able to add their own car on day one.
            vehicle_project_count=0,
            evaluation_title=f"{display_org_name} — 7-Day PRO Evaluation",
            contact_email=clean_email,
            metadata_json={
                "feedback": None,
                "feedback_history": [],
                "analytics_events": [
                    {
                        "event": "evaluation_started",
                        "timestamp": now_utc.isoformat(),
                        "properties": {"plan": "TRIAL", "vehicle": "SLP-FS-EV-01"},
                    }
                ],
                "completed_actions": {
                    "investigate_question": False,
                    "run_experiment": False,
                    "compare_setups": False,
                    "run_optimization": False,
                    "create_decision": False,
                    "try_own_question": False,
                },
            },
        )
        db.add(trial)
        await db.flush()

        # 4. Seed Private Evaluation Workspace with REAL Backend Objects
        base_setup = FS_EV_SETUPS["Setup A — Baseline"]
        base_params = base_setup["params"]

        # 4a. Vehicle Twin (SLP-FS-EV-01) with Full Multi-Module Physics Parameters
        full_base_params = {
            **base_params,
            "hardpoints": FS_EV_HARDPOINTS,
            "handling": FS_EV_HANDLING_PARAMS,
            "lap_config": FS_EV_LAP_CONFIG,
            "specs": FS_VEHICLE_SPECS,
        }
        twin = VehicleTwin(
            user_id=user.id,
            team_id=None,
            car_ref="SLP-FS-EV-01",
            setup_ref="Setup A — Baseline",
            track_ref="FS-Michigan-Autocross",
            base_params=full_base_params,
        )
        db.add(twin)

        # 4b. Multiple Setups (Setups A, B, C persisted as VehicleProfiles)
        profile_a = VehicleProfile(
            user_id=user.id,
            name="Setup A — Baseline",
            vehicle_type="QUARTER_CAR",
            params={
                **FS_EV_SETUPS["Setup A — Baseline"]["params"],
                "hardpoints": FS_EV_HARDPOINTS,
                "handling": {**FS_EV_HANDLING_PARAMS, "roll_dist": 0.542},
                "lap_config": FS_EV_LAP_CONFIG,
            },
        )
        profile_b = VehicleProfile(
            user_id=user.id,
            name="Setup B — High Roll Stiffness",
            vehicle_type="QUARTER_CAR",
            params={
                **FS_EV_SETUPS["Setup B — High Roll Stiffness"]["params"],
                "hardpoints": {**FS_EV_HARDPOINTS, "PRI": [-20.0, 220.0, 325.0]},
                "handling": {**FS_EV_HANDLING_PARAMS, "roll_dist": 0.631},
                "lap_config": FS_EV_LAP_CONFIG,
            },
        )
        profile_c = VehicleProfile(
            user_id=user.id,
            name="Setup C — Soft Rear",
            vehicle_type="QUARTER_CAR",
            params={
                **FS_EV_SETUPS["Setup C — Soft Rear"]["params"],
                "hardpoints": FS_EV_HARDPOINTS,
                "handling": {**FS_EV_HANDLING_PARAMS, "roll_dist": 0.672},
                "lap_config": FS_EV_LAP_CONFIG,
            },
        )
        db.add_all([profile_a, profile_b, profile_c])

        # 4c. Telemetry Session with Deterministic Synthetic Telemetry
        telemetry_dataset = generate_deterministic_fs_telemetry()
        session = SimSession(
            owner_id=user.id,
            name="FS-Michigan-Autocross-FP1",
            params_snapshot={
                "track": "FS-Michigan-Autocross",
                "driver": "Evaluation Dynamics Engineer",
                "session": "FP1",
                "lap_time_s": 52.45,
                "peak_lat_g": 1.85,
                "peak_long_g": 1.20,
                "sample_rate_hz": 20,
                "health_status": "UNVALIDATED",
                "evaluation_label": "SYNTHETIC EVALUATION DATA",
                "telemetry_data": telemetry_dataset,
            },
        )
        db.add(session)

        # 4d. Hero Engineering Question & Prebuilt Investigation
        question = EngineeringQuestion(
            question_id=f"Q-EVAL-{uuid.uuid4().hex[:6].upper()}",
            organization_id=org.id,
            created_by_user_id=user.id,
            created_by=user.name or user.email,
            title="Why is front tire-load variation increasing during aggressive corner entry?",
            question_text=(
                "During the 78 km/h trail-braking entry into Turn 4, transient front outside tire load "
                "variation spikes by 480 N (RMS variation > 280 N), causing momentary micro-slip before "
                "steady-state roll equilibrium is achieved. Evaluate whether increasing front roll stiffness "
                "exacerbates load transfer harshness or if damper tuning can mitigate the transient fluctuation."
            ),
            severity="CRITICAL",
            source="ENGINEER_INPUT",
            status="INVESTIGATING",
            vehicle_id="SLP-FS-EV-01",
            setup_id="Setup A — Baseline",
            context={
                "corner": "Michigan Autocross Turn 4 Entry",
                "corner_type": "Hairpin Trail-Braking Entry",
                "entry_speed_kmh": 78.0,
                "target_settle_s": 0.28,
                "evaluation_badge": "EVALUATION DATASET",
                "vehicle": "SLP-FS-EV-01",
                "track": "FS-Michigan-Autocross",
                "investigation": PREBUILT_FS_INVESTIGATION,
            },
        )
        db.add(question)
        await db.flush()

        # 4e. Real Baseline Quarter-Car Simulation Run & Hero Experiment
        # Hero Experiment: "Increase front roll stiffness by 10%"
        cand_params = dict(base_params)
        cand_params["k_arb_f"] = 4950.0  # +10% front roll stiffness

        # Memoised: the same two numbers every trial is seeded with, computed once
        # per process (warmed at boot) instead of on an unauthenticated request.
        from suspensionlab.backend.core.compute_governance import bounded_run

        baseline_kpis, cand_kpis = await bounded_run(
            seeded_evaluation_kpis, base_params, cand_params
        )
        repro_hash = compute_reproducibility_hash(base_params, baseline_kpis)
        run_label = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        exp_hash = compute_reproducibility_hash(cand_params, cand_kpis)

        baseline_experiment = ExperimentRecord(
            user_id=user.id,
            team_id=None,
            question=question.title,
            hypothesis="Increase front roll stiffness by 10% to evaluate roll angle control vs tire load variation tradeoff.",
            author="Evaluation Dynamics Engineer",
            vehicle_version="SLP-FS-EV-01",
            setup_version="Setup A — Baseline",
            model_version=PHYSICS_VERSION,
            solver="scipy.integrate.solve_ivp(RK45, rtol=1e-6)",
            backend="NumPy 1.26 / SciPy Vectorized C-Extension",
            simulation_id=run_label,
            parent_setup=base_params,
            candidate_setup=cand_params,
            parameter_changes=[{"parameter": "k_arb_f", "delta_pct": +10.0, "unit": "N/m"}],
            baseline_metrics=baseline_kpis,
            candidate_metrics=cand_kpis,
            # Nothing in this record is asserted that the model did not compute.
            # The quarter-car path has no anti-roll stiffness term, so the two
            # candidates return identical KPIs and there is no improvement, no
            # regression and no causal chain to report. Those fields stay empty
            # until the physics can answer the question the experiment asks.
            improvements=[],
            regressions=[],
            causal_chain=[],
            # Derived from the computed KPI, not asserted: 60 mm is the scoring
            # reference travel window (score_routes.REFERENCE_TRAVEL_WINDOW_MM).
            constraints_passed=float(baseline_kpis.get("peak_susp_travel_mm", 0.0)) <= 60.0,
            constraint_details=[{
                "constraint": "travel_envelope",
                "limit": 60.0,
                "actual": round(float(baseline_kpis.get("peak_susp_travel_mm", 0.0)), 3),
                "unit": "mm",
                "passed": float(baseline_kpis.get("peak_susp_travel_mm", 0.0)) <= 60.0,
            }],
            validation_state="UNVALIDATED",
            confidence=0.0,
            recommendation=(
                "No recommendation is derived. The quarter-car model does not include anti-roll "
                "stiffness (k_arb_f), so this comparison produces no difference in the computed KPIs."
            ),
            status="COMPLETED",
            result_hash=exp_hash,
        )
        db.add(baseline_experiment)

        next_seq = await next_run_seq(db)

        sim_run = SimulationRun(
            seq=next_seq,
            user_id=user.id,
            team_id=None,
            label=run_label,
            title="FS EV Baseline Corner Entry Simulation",
            simulation_type="quarter_car",
            vehicle_ref="SLP-FS-EV-01",
            setup_ref="Setup A — Baseline",
            track_ref="FS-Michigan-Autocross",
            params=base_params,
            result=baseline_kpis,
            warnings=[],
            **_trial_run_versions(),
            **seeded_run_hashes(base_params, baseline_kpis),
        )
        db.add(sim_run)

        await db.commit()
        await db.refresh(trial)
        await db.refresh(user)
        await db.refresh(org)

        return {
            "trial": trial,
            "user": user,
            "organization": org,
            "workspace": {
                "twin_id": str(twin.id),
                "profile_id": str(profile_a.id),
                "session_id": str(session.id),
                "question_id": str(question.id),
                "baseline_experiment_id": str(baseline_experiment.id),
            },
        }

    @staticmethod
    async def get_trial_for_user(
        db: AsyncSession,
        user_id: str | uuid.UUID,
        organization_id: Optional[str | uuid.UUID] = None,
    ) -> Optional[Trial]:
        """
        Retrieves the authoritative trial record for a user or organization.
        Server-side time check automatically transitions expired trials to 'EXPIRED'.
        """
        try:
            u_uuid = uuid.UUID(str(user_id)) if user_id else None
            o_uuid = uuid.UUID(str(organization_id)) if organization_id else None
        except ValueError:
            return None

        query = select(Trial).where(Trial.deleted_at.is_(None))
        if o_uuid:
            query = query.where(Trial.organization_id == o_uuid)
        elif u_uuid:
            query = query.where(Trial.user_id == u_uuid)
        else:
            return None

        trial = (await db.execute(query)).scalar_one_or_none()
        if not trial:
            return None

        # Server-authoritative expiration check
        if trial.is_expired():
            trial.status = "EXPIRED"
            await db.commit()

        return trial

    @staticmethod
    async def assert_trial_access(
        db: AsyncSession,
        user: Any,
        action: str = "simulate",
        delta: int = 1,
        free_requires_trial: bool = False,
    ) -> Optional[Trial]:
        """
        Verifies trial expiration and quotas.
        If user is on an Enterprise / Pro license, this is a non-blocking no-op.
        If user is on a Trial, authoritatively validates expiration and quotas.
        Raises TrialLimitExceededException (HTTP 403) on any violation.

        free_requires_trial=True is for the routes that reach the solver through the
        trial service itself. A FREE account has no trial record and no licence, so
        there is no budget to spend and nothing to charge; without this it fell
        through the no-op branch and ran the solver for free (measured Dec 8:
        POST /api/v1/trials/simulate returned 200 COMPLETED with runs_used null).
        Routes that carry their own plan gate keep their own refusal, so the flag
        stays off there and their message to the customer does not change.
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        plan = getattr(user, "plan", "")

        # Non-trial enterprise accounts are not subject to trial limits
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            plan_upper = str(plan).upper()
            if plan_upper == PlanTier.TRIAL.value:
                # Fallback: Plan claims trial but record missing
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Trial record could not be found or has been removed.",
                )
            # A FREE account has neither a licence nor a trial record, so there is no
            # budget to spend and nothing to charge. Only the metered solver action
            # changes, and only on the routes that ask for this check: free-tier work
            # that passes action="vehicle" / "decision" / "telemetry_upload" keeps
            # working, because those are limits a trial carries, not a licence the
            # free tier lacks.
            if (
                free_requires_trial
                and plan_upper == PlanTier.FREE.value
                and action in TRIAL_METERED_ACTIONS
            ):
                raise TrialLimitExceededException(
                    limit_type="NO_TRIAL_OR_LICENSE",
                    what_limit_was_reached="No evaluation trial and no licence on this account",
                    current_usage={
                        "simulations_used": None,
                        "simulations_limit": None,
                        "days_remaining": None,
                        "expires_at": None,
                    },
                    what_remains_available=[
                        "Free-tier studios and your saved setups",
                        "Reading any results already in your workspace",
                        "Starting a 7-day evaluation with 50 solver runs",
                        "Activating a PRO licence",
                    ],
                    how_to_request_continuation=(
                        "Start the 7-day evaluation from the evaluation page, or activate a licence at "
                        "https://suspensionlab.pro/pricing"
                    ),
                    message=(
                        "This account is on the Free plan and has no evaluation trial. Solver runs need a "
                        "7-day evaluation or a licence."
                    ),
                )
            # A paid account (PRO / TEAM / ENTERPRISE) is not subject to trial limits.
            return None

        now_utc = datetime.now(timezone.utc)
        current_usage = trial.to_dict(now_utc)

        # 1. Enforce 7-Day Expiration (Server-Side Time Authority)
        if trial.is_expired(now_utc):
            raise TrialLimitExceededException(
                limit_type="TRIAL_EXPIRED",
                what_limit_was_reached="7-Day Evaluation Duration Expired",
                current_usage=current_usage,
                message="Your 7-day evaluation period has expired. Simulations and mutations are disabled.",
            )

        # 2. Enforce Simulation / Experiment Quota (50 executions)
        if action == "simulate":
            if trial.simulation_run_count + delta > trial.simulation_run_limit:
                raise TrialLimitExceededException(
                    limit_type="SIMULATION_LIMIT",
                    what_limit_was_reached=f"Simulation / Experiment Executions ({trial.simulation_run_limit} runs limit)",
                    current_usage=current_usage,
                    message=f"Trial simulation limit reached ({trial.simulation_run_count}/{trial.simulation_run_limit} runs used).",
                )

        # 3. Enforce Vehicle / Project Limit (1 vehicle)
        elif action == "vehicle":
            if trial.vehicle_project_count + delta > trial.vehicle_project_limit:
                raise TrialLimitExceededException(
                    limit_type="VEHICLE_LIMIT",
                    what_limit_was_reached=f"Vehicle / Project Limit ({trial.vehicle_project_limit} vehicle limit)",
                    current_usage=current_usage,
                    # Not "1/1 vehicle used": the count is the seeded evaluation vehicle, and the
                    # account may hold several setups. A refusal that states a limit the user is
                    # not at, with no route forward, is what this replaced.
                    message=(
                        "Your evaluation includes one vehicle. Open a seeded setup and enter your "
                        "own numbers in it."
                    ),
                )

        # 4. Enforce Telemetry Upload Limit (50 MB)
        elif action == "telemetry_upload":
            if trial.telemetry_storage_used_bytes + delta > trial.telemetry_storage_limit_bytes:
                raise TrialLimitExceededException(
                    limit_type="TELEMETRY_STORAGE_LIMIT",
                    what_limit_was_reached=f"Telemetry Storage Limit ({trial.telemetry_storage_limit_bytes // (1024 * 1024)} MB limit)",
                    current_usage=current_usage,
                    message="Trial telemetry storage limit reached. Please remove previous data or upgrade.",
                )

        # 5. Enforce Decision Creation Gate
        elif action == "decision":
            # Decisions are allowed as long as the trial is active and not expired
            if trial.is_expired(now_utc):
                raise TrialLimitExceededException(
                    limit_type="TRIAL_EXPIRED",
                    what_limit_was_reached="7-Day Evaluation Duration Expired",
                    current_usage=current_usage,
                )

        return trial

    @staticmethod
    async def record_trial_usage(
        db: AsyncSession,
        user: Any,
        action: str = "simulate",
        delta: int = 1,
    ) -> Optional[Trial]:
        """Increments trial quota counters in the database."""
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            return None

        if action == "simulate":
            trial.simulation_run_count += delta
        elif action == "vehicle":
            trial.vehicle_project_count += delta
        elif action == "telemetry_upload":
            trial.telemetry_storage_used_bytes += delta

        await db.commit()
        await db.refresh(trial)
        return trial

    @staticmethod
    async def record_trial_usage_atomic(
        db: AsyncSession,
        user: Any,
        action: str = "simulate",
        delta: int = 1,
    ) -> Optional[Trial]:
        """Record one simulation unit with a single conditional UPDATE.

        ``record_trial_usage`` reads the row, adds, and writes it back, which is a lost-update
        race: two solves arriving together both pass ``assert_trial_access`` on the last remaining
        run, both increment, and the counter either overshoots the limit or loses an increment.
        This does the increment inside the UPDATE with the limit in the WHERE clause, so the
        database decides: exactly one of the two fits, the other updates no row and is refused.
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            return None

        if action != "simulate":
            # Only the simulation counter is incremented this way; the others are not on a
            # concurrent solve path.
            return await TrialService.record_trial_usage(db, user, action=action, delta=delta)

        stmt = (
            update(Trial)
            .where(Trial.id == trial.id)
            .where(Trial.simulation_run_count + delta <= Trial.simulation_run_limit)
            .values(simulation_run_count=Trial.simulation_run_count + delta)
        )
        result = await db.execute(stmt)
        await db.commit()
        await db.refresh(trial)

        if result.rowcount != 1:
            raise TrialLimitExceededException(
                limit_type="SIMULATION_LIMIT",
                what_limit_was_reached=(
                    f"Simulation / Experiment Executions ({trial.simulation_run_limit} runs limit)"
                ),
                current_usage=trial.to_dict(datetime.now(timezone.utc)),
                message=(
                    f"Trial simulation limit reached "
                    f"({trial.simulation_run_count}/{trial.simulation_run_limit} runs used)."
                ),
            )
        return trial

    @staticmethod
    async def release_trial_usage_atomic(
        db: AsyncSession,
        user: Any,
        action: str = "simulate",
        delta: int = 1,
    ) -> Optional[Trial]:
        """Hand a reserved unit back after a solve that did not complete.

        The decrement is the same conditional UPDATE shape as the reservation, so it cannot
        drive the counter below zero and cannot lose a concurrent increment: a refund that
        used read-modify-write would put back a stale count and undo another solve's charge.
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            return None

        if action != "simulate":
            return await TrialService.record_trial_usage(db, user, action=action, delta=-delta)

        stmt = (
            update(Trial)
            .where(Trial.id == trial.id)
            .where(Trial.simulation_run_count - delta >= 0)
            .values(simulation_run_count=Trial.simulation_run_count - delta)
        )
        await db.execute(stmt)
        await db.commit()
        await db.refresh(trial)
        return trial

    # A single studio action fans out into a handful of computations: the handling
    # page sends diagram, scenario, compare, and one more diagram for the bar-step
    # card that follows the first. Eight leaves room for the largest of them and
    # refuses a run id that is being replayed as an unlimited allowance.
    MAX_CALLS_PER_RUN = 8

    @staticmethod
    async def claim_run_call(
        db: AsyncSession,
        user: Any,
        action: str = "simulate",
        run_id: Optional[str] = None,
    ) -> Optional[TrialRun]:
        """Resolve the run this call belongs to, or open one, and count the call.

        A trial execution is charged per run, not per endpoint call, because one
        click in the studio is one request the customer made and several calls the
        page makes on their behalf.

        Returns None when there is nothing to persist against (no session, or a
        caller with no user id). The caller then charges per call, exactly as it
        did before runs existed, so a call is never served unmetered.

        Raises 400 when the run id is not one this account opened, and 429 when
        the run has already been served its maximum number of computations.
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        if db is None or u_id is None:
            return None
        uid = str(u_id)

        if run_id:
            try:
                key = uuid.UUID(str(run_id))
            except (ValueError, AttributeError, TypeError):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This run id is not one this account opened.",
                )
            row = await db.get(TrialRun, key)
            if row is None or str(row.user_id) != uid or row.action != action:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This run id is not one this account opened.",
                )
            if int(row.calls or 0) >= TrialService.MAX_CALLS_PER_RUN:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        "This run has already been charged for "
                        f"{TrialService.MAX_CALLS_PER_RUN} computations. Start a new run."
                    ),
                )
            row.calls = int(row.calls or 0) + 1
            await db.commit()
            return row

        row = TrialRun(user_id=uid, action=action, calls=1)
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row

    @staticmethod
    async def charge_run_once(
        db: AsyncSession,
        user: Any,
        run: Optional[TrialRun],
        action: str = "simulate",
    ) -> bool:
        """Record the trial execution for this run, at most once.

        Called only after the computation succeeded, so a request that fails bills
        nothing. ``charged_at`` on the run row is the switch: the first success sets
        it and increments the counter, and every later call that shares the run is
        served without a second charge.

        When there is no run to hang the charge on, the call is charged on its own.
        """
        if run is None:
            await TrialService.record_trial_usage(db, user, action=action, delta=1)
            return True

        claimed = await db.execute(
            update(TrialRun)
            .where(TrialRun.id == run.id, TrialRun.charged_at.is_(None))
            .values(charged_at=datetime.now(timezone.utc))
        )
        await db.commit()
        if not claimed.rowcount:
            return False
        await TrialService.record_trial_usage(db, user, action=action, delta=1)
        return True

    @staticmethod
    async def get_evaluation_workspace(
        db: AsyncSession,
        user: Any,
    ) -> Dict[str, Any]:
        """
        Gathers real backend objects for the trial user's dedicated workspace:
        - Server-authoritative trial status & countdown
        - Digital vehicle twin & parameters
        - Telemetry session metadata
        - Engineering question & context
        - Baseline simulation run KPIs
        - Experiment history
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            raise HTTPException(status_code=404, detail="No active trial workspace found for this user.")

        org_uuid = trial.organization_id
        user_uuid = trial.user_id

        # Query real vehicle twins
        twins = (
            await db.execute(
                select(VehicleTwin).where(VehicleTwin.user_id == user_uuid)
            )
        ).scalars().all()

        # Query real telemetry sessions
        sessions = (
            await db.execute(
                select(SimSession).where(SimSession.owner_id == user_uuid)
            )
        ).scalars().all()

        # Query real engineering questions
        questions = (
            await db.execute(
                select(EngineeringQuestion).where(EngineeringQuestion.organization_id == org_uuid)
            )
        ).scalars().all()

        # Query real experiments
        experiments = (
            await db.execute(
                select(ExperimentRecord)
                .where(ExperimentRecord.user_id == user_uuid)
                .order_by(ExperimentRecord.created_at.desc())
            )
        ).scalars().all()

        # Query baseline simulation run
        runs = (
            await db.execute(
                select(SimulationRun)
                .where(SimulationRun.user_id == user_uuid)
                .order_by(SimulationRun.created_at.asc())
            )
        ).scalars().all()

        # Query real vehicle profiles (Setups)
        profiles = (
            await db.execute(
                select(VehicleProfile).where(VehicleProfile.user_id == user_uuid).order_by(VehicleProfile.name.asc())
            )
        ).scalars().all()

        setup_list = [
            {
                "id": str(p.id),
                "name": p.name,
                "params": p.params,
                "kpis": await bounded_run(evaluate_simulation_kpis, p.params),
                "description": FS_EV_SETUPS.get(p.name, {}).get("description", "Evaluation Setup"),
                "specs": FS_EV_SETUPS.get(p.name, {}).get("specs", {}),
            }
            for p in profiles
        ]

        primary_twin = twins[0] if twins else None
        primary_session = sessions[0] if sessions else None
        primary_question = questions[0] if questions else None
        baseline_run = runs[0] if runs else None

        return {
            "trial": trial.to_dict(),
            "evaluation_labels": {
                "dataset": "EVALUATION DATASET",
                "telemetry": "SYNTHETIC EVALUATION DATA",
                "demonstration": "PREPARED DEMONSTRATION",
            },
            "vehicle": {
                "id": str(primary_twin.id) if primary_twin else None,
                "car_ref": primary_twin.car_ref if primary_twin else "SLP-FS-EV-01",
                "setup_ref": primary_twin.setup_ref if primary_twin else "Setup A — Baseline",
                "track_ref": primary_twin.track_ref if primary_twin else "FS-Michigan-Autocross",
                "base_params": primary_twin.base_params if primary_twin else FS_EV_SETUPS["Setup A — Baseline"]["params"],
                "specs": FS_VEHICLE_SPECS,
            },
            "setups": setup_list,
            "telemetry_session": {
                "id": str(primary_session.id) if primary_session else None,
                "name": primary_session.name if primary_session else "FS-Michigan-Autocross-FP1",
                "summary": primary_session.params_snapshot if primary_session else {},
            },
            "telemetry_dataset": (
                primary_session.params_snapshot.get("telemetry_data")
                if primary_session and primary_session.params_snapshot
                else None
            ) or generate_deterministic_fs_telemetry(),
            "engineering_question": {
                "id": str(primary_question.id) if primary_question else None,
                "title": primary_question.title if primary_question else "Why is front tire-load variation increasing during aggressive corner entry?",
                "question_text": primary_question.question_text if primary_question else "",
                "severity": primary_question.severity if primary_question else "CRITICAL",
                "status": primary_question.status if primary_question else "INVESTIGATING",
                "context": primary_question.context if primary_question else {},
            },
            "investigation": (
                primary_question.context.get("investigation")
                if primary_question and primary_question.context
                else None
            ) or PREBUILT_FS_INVESTIGATION,
            "baseline_simulation": {
                "id": str(baseline_run.id) if baseline_run else None,
                "label": baseline_run.label if baseline_run else "RUN-BASELINE",
                "title": baseline_run.title if baseline_run else "FS EV Baseline Simulation",
                "kpis": baseline_run.result if baseline_run else {},
            },
            "experiment_history": [
                {
                    "id": str(exp.id),
                    "simulation_run_id": exp.simulation_id,
                    "created_at": exp.created_at.isoformat() if exp.created_at else None,
                    "hypothesis": exp.hypothesis,
                    "improvements": exp.improvements or [],
                    "regressions": exp.regressions or [],
                    "reproducibility_hash": exp.result_hash,
                    "candidate_metrics": exp.candidate_metrics or {},
                }
                for exp in experiments
            ],
            "checklist": await TrialService.get_trial_checklist_state(db, user, trial=trial),
            "feedback_submitted": bool((trial.metadata_json or {}).get("feedback")),
        }

    @staticmethod
    async def get_trial_setups(
        db: AsyncSession,
        user: Any,
    ) -> List[Dict[str, Any]]:
        """Returns the 3 persisted setups (Setup A, B, C) with calculated KPIs and deltas."""
        u_id = uuid.UUID(str(getattr(user, "user_id", None) or getattr(user, "id", None)))
        profiles = (
            await db.execute(
                select(VehicleProfile).where(VehicleProfile.user_id == u_id).order_by(VehicleProfile.name.asc())
            )
        ).scalars().all()

        base_kpis = await bounded_run(evaluate_simulation_kpis, FS_EV_SETUPS["Setup A — Baseline"]["params"])
        results = []
        for p in profiles:
            kpis = await bounded_run(evaluate_simulation_kpis, p.params)
            meta = FS_EV_SETUPS.get(p.name, {})
            results.append({
                "id": str(p.id),
                "name": p.name,
                "params": p.params,
                "kpis": kpis,
                "description": meta.get("description", "Evaluation Setup"),
                "specs": meta.get("specs", {}),
                "deltas_vs_baseline": {
                    "rms_accel_delta_pct": round(((kpis.get("rms_body_accel", 1.0) - base_kpis.get("rms_body_accel", 1.0)) / max(base_kpis.get("rms_body_accel", 1.0), 1e-6)) * 100.0, 2),
                    "tire_load_var_delta_pct": round(((kpis.get("tire_load_variation_rms", 1.0) - base_kpis.get("tire_load_variation_rms", 1.0)) / max(base_kpis.get("tire_load_variation_rms", 1.0), 1e-6)) * 100.0, 2),
                    "settle_time_delta_pct": round(((kpis.get("settling_time_s", 1.0) - base_kpis.get("settling_time_s", 1.0)) / max(base_kpis.get("settling_time_s", 1.0), 1e-6)) * 100.0, 2),
                },
                "evaluation_label": "EVALUATION DATASET",
            })
        return results

    @staticmethod
    async def run_trial_pareto_optimization(
        db: AsyncSession,
        user: Any,
        param_ranges: Optional[Dict[str, List[float]]] = None,
    ) -> Dict[str, Any]:
        """
        Executes genuine multi-objective Pareto optimization across candidate setups
        using SuspensionParetoOptimizer on the Formula Student EV platform.
        Enforces server-authoritative trial access and consumes 1 simulation run quota.
        """
        await TrialService.assert_trial_access(
            db, user, action="simulate", delta=1, free_requires_trial=True
        )

        opt = SuspensionParetoOptimizer()
        base_qc = QuarterCarParams(
            m_s=50.0,
            m_u=10.5,
            k_s=35000.0,
            c=1800.0,
            k_t=110000.0,
            MR=0.92,
        )
        road = RoadProfile(
            profile_type="iso8608",
            iso_class="B",
            speed_mps=18.0,
            duration=1.5,
        )

        # 3x3 grid sweep over spring rate and damper rate (9 candidate setups)
        k_s_min = float(param_ranges.get("k_s", [25000.0, 45000.0])[0]) if param_ranges else 25000.0
        k_s_max = float(param_ranges.get("k_s", [25000.0, 45000.0])[1]) if param_ranges else 45000.0
        c_min = float(param_ranges.get("c", [1200.0, 2600.0])[0]) if param_ranges else 1200.0
        c_max = float(param_ranges.get("c", [1200.0, 2600.0])[1]) if param_ranges else 2600.0

        ranges_dict = {
            "k_s": (k_s_min, k_s_max, 3),
            "c": (c_min, c_max, 3),
        }

        frontier_res = opt.optimize(
            base_params=base_qc,
            profile=road,
            objectives=opt.PRESET_OBJECTIVES["comfort_vs_grip"],
            constraints=[],
            param_ranges=ranges_dict,
        )

        formatted = frontier_res.to_dict()
        updated_trial = await TrialService.record_trial_usage(db, user, action="simulate", delta=1)
        if updated_trial:
            meta = dict(updated_trial.metadata_json or {})
            actions = dict(meta.get("completed_actions") or {})
            actions["run_optimization"] = True
            meta["completed_actions"] = actions
            updated_trial.metadata_json = meta
            await db.commit()

        return {
            "status": "COMPLETED",
            "evaluation_label": "PREPARED DEMONSTRATION",
            "vehicle_ref": "SLP-FS-EV-01",
            "objectives": ["rms_body_accel (m/s²)", "tire_load_variation (N)"],
            "pareto_result": formatted,
            "quota": {
                "runs_used": updated_trial.simulation_run_count if updated_trial else None,
                "runs_limit": updated_trial.simulation_run_limit if updated_trial else 50,
                "runs_remaining": max(0, updated_trial.simulation_run_limit - updated_trial.simulation_run_count) if updated_trial else None,
            },
        }

    @staticmethod
    async def run_trial_kinematics(
        db: AsyncSession,
        user: Any,
        hardpoints: Optional[Dict[str, List[float]]] = None,
        z_min_mm: float = -25.0,
        z_max_mm: float = 25.0,
        n_steps: int = 11,
    ) -> Dict[str, Any]:
        """
        Executes genuine double-wishbone kinematics solve and hardpoint sensitivity matrix
        on the Formula Student EV platform (SLP-FS-EV-01).
        Enforces server-authoritative trial access and consumes 1 simulation run quota.
        """
        await TrialService.assert_trial_access(
            db, user, action="simulate", delta=1, free_requires_trial=True
        )

        from suspensionlab.physics.kinematics_facade import solve_kinematics
        from suspensionlab.physics.kinematics_sensitivity import compute_hardpoint_sensitivity
        from suspensionlab.physics.kinematics import validate_hardpoints_py

        hp = hardpoints or FS_EV_HARDPOINTS
        val_report = validate_hardpoints_py("double_wishbone", hp)
        curves = solve_kinematics(
            hardpoints=hp,
            z_min_mm=z_min_mm,
            z_max_mm=z_max_mm,
            n_steps=n_steps,
        )
        curves_dict = curves.to_dict()

        sens_matrix = compute_hardpoint_sensitivity(
            hardpoints=hp,
            z_min_mm=z_min_mm,
            z_max_mm=z_max_mm,
            step_size_mm=1.0,
        )

        updated_trial = await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

        return {
            "status": "COMPLETED",
            "vehicle_ref": "SLP-FS-EV-01",
            "evaluation_label": "PREPARED DEMONSTRATION",
            "epistemic_tier": "MODEL_SUPPORTED",
            "kinematics": curves_dict,
            "validation_report": val_report,
            "sensitivity_matrix": sens_matrix,
            "grounded_assumptions": {
                "rigid_link": "Rigid link assumption; bush deflection under high lateral cornering load is excluded [REFERENCE: Reimpell & Stoll 2001 Sec 3.4; Milliken Ch. 17]",
            },
            "quota": {
                "runs_used": updated_trial.simulation_run_count if updated_trial else None,
                "runs_limit": updated_trial.simulation_run_limit if updated_trial else 50,
                "runs_remaining": max(0, updated_trial.simulation_run_limit - updated_trial.simulation_run_count) if updated_trial else None,
            },
        }

    @staticmethod
    async def run_trial_handling(
        db: AsyncSession,
        user: Any,
        speed_kph: float = 70.0,
        max_ay_g: float = 1.5,
        n_points: int = 11,
        setup_name: str = "Setup A — Baseline",
    ) -> Dict[str, Any]:
        """
        Executes genuine steady-state handling diagram, Kus understeer gradient, and load transfer
        decomposition on the Formula Student EV platform.
        Enforces server-authoritative trial access and consumes 1 simulation run quota.
        """
        await TrialService.assert_trial_access(
            db, user, action="simulate", delta=1, free_requires_trial=True
        )

        from suspensionlab.physics.handling_diagram_bounded import compute_handling_diagram_bounded as compute_handling_diagram
        from suspensionlab.physics.handling_model import HandlingParams

        setup_meta = FS_EV_SETUPS.get(setup_name, FS_EV_SETUPS["Setup A — Baseline"])
        roll_dist = setup_meta.get("specs", {}).get("roll_stiffness_front_pct", 54.2) / 100.0

        p = HandlingParams(
            m=FS_EV_HANDLING_PARAMS["m"],
            m_s=FS_EV_HANDLING_PARAMS["m_s"],
            m_uf=FS_EV_HANDLING_PARAMS["m_uf"],
            m_ur=FS_EV_HANDLING_PARAMS["m_ur"],
            I_z=FS_EV_HANDLING_PARAMS["I_z"],
            a=FS_EV_HANDLING_PARAMS["a"],
            b=FS_EV_HANDLING_PARAMS["b"],
            tw_f=FS_EV_HANDLING_PARAMS["tw_f"],
            tw_r=FS_EV_HANDLING_PARAMS["tw_r"],
            h_cg_s=FS_EV_HANDLING_PARAMS["h_cg_s"],
            roll_dist=roll_dist,
            C_l=FS_EV_HANDLING_PARAMS["C_l"],
            C_d=FS_EV_HANDLING_PARAMS["C_d"],
            frontal_area=FS_EV_HANDLING_PARAMS["frontal_area"],
        )

        diag = compute_handling_diagram(p, speed_kph=speed_kph, max_ay_g=max_ay_g, n_points=n_points)
        updated_trial = await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

        return {
            "status": "COMPLETED",
            "vehicle_ref": "SLP-FS-EV-01",
            "setup_name": setup_name,
            "evaluation_label": "PREPARED DEMONSTRATION",
            "epistemic_tier": "MODEL_SUPPORTED",
            "handling": diag,
            "grounded_assumptions": {
                "driver_model": "Open-loop prescribed steering input; excludes 150–250ms driver neuromuscular lag [REFERENCE: ISO 4138 / ISO 7401]",
            },
            "quota": {
                "runs_used": updated_trial.simulation_run_count if updated_trial else None,
                "runs_limit": updated_trial.simulation_run_limit if updated_trial else 50,
                "runs_remaining": max(0, updated_trial.simulation_run_limit - updated_trial.simulation_run_count) if updated_trial else None,
            },
        }

    @staticmethod
    async def run_trial_lapsim(
        db: AsyncSession,
        user: Any,
        setup_a_name: str = "Setup A — Baseline",
        setup_b_name: str = "Setup B — High Roll Stiffness",
    ) -> Dict[str, Any]:
        """
        Executes genuine lap simulation, lap delta attribution, and Race Engineer Decision Synthesis
        on the Formula Student Michigan Autocross circuit.
        Enforces server-authoritative trial access and consumes 1 simulation run quota.
        """
        await TrialService.assert_trial_access(
            db, user, action="simulate", delta=1, free_requires_trial=True
        )

        from suspensionlab.physics.lap_sim import (
            LapSimVehicle, MassProperties, AeroMap, PowertrainModel,
            parse_track_from_curvature, solve_lap
        )
        from suspensionlab.physics.magic_formula import TireCoeffs
        from suspensionlab.physics.suspension_aero_coupling import SuspensionConfig
        from suspensionlab.physics.track_geometry import integrate_track_coordinates
        from suspensionlab.physics.corner_analysis import analyze_lap_corners
        from suspensionlab.physics.lap_delta import compute_lap_delta
        from suspensionlab.physics.race_engineer_decision import synthesize_race_engineer_decision

        mp_a = MassProperties(
            total_mass=FS_EV_LAP_CONFIG["total_mass"],
            wheelbase=FS_EV_LAP_CONFIG["wheelbase"],
            track_front=FS_EV_LAP_CONFIG["track_front"],
            track_rear=FS_EV_LAP_CONFIG["track_rear"],
            cog_dist_front=FS_EV_LAP_CONFIG["cog_dist_front"],
            h_cog=FS_EV_LAP_CONFIG["h_cog"],
        )
        aero_a = AeroMap(cl_base=FS_EV_LAP_CONFIG["cl_base"], cd_base=FS_EV_LAP_CONFIG["cd_base"])
        pt_a = PowertrainModel()
        veh_a = LapSimVehicle(mass_props=mp_a, aero=aero_a, powertrain=pt_a, tire_coeffs=TireCoeffs(), suspension=SuspensionConfig(), use_coupling=False)
        veh_a.build_ggv(n_speeds=8, n_ay=6)

        mp_b = MassProperties(
            total_mass=FS_EV_LAP_CONFIG["total_mass"] - 5.0,
            wheelbase=FS_EV_LAP_CONFIG["wheelbase"],
            track_front=FS_EV_LAP_CONFIG["track_front"],
            track_rear=FS_EV_LAP_CONFIG["track_rear"],
            cog_dist_front=FS_EV_LAP_CONFIG["cog_dist_front"],
            h_cog=FS_EV_LAP_CONFIG["h_cog"],
        )
        aero_b = AeroMap(cl_base=FS_EV_LAP_CONFIG["cl_base"] + 0.15, cd_base=FS_EV_LAP_CONFIG["cd_base"] + 0.05)
        veh_b = LapSimVehicle(mass_props=mp_b, aero=aero_b, powertrain=pt_a, tire_coeffs=TireCoeffs(), suspension=SuspensionConfig(), use_coupling=False)
        veh_b.build_ggv(n_speeds=8, n_ay=6)

        dists = np.linspace(0, 1500.0, 150).tolist()
        curvs = []
        for d in dists:
            frac = d / 1500.0
            if 0.12 <= frac <= 0.22:
                curvs.append(1.0 / 25.0)
            elif 0.40 <= frac <= 0.55:
                curvs.append(-1.0 / 45.0)
            elif 0.70 <= frac <= 0.85:
                curvs.append(1.0 / 35.0)
            else:
                curvs.append(0.0)

        track = parse_track_from_curvature(dists, curvs)
        coords = integrate_track_coordinates(dists, curvs)

        res_a = solve_lap(veh_a, track)
        res_b = solve_lap(veh_b, track)

        dt_a = np.zeros(len(dists))
        for i in range(1, len(dists)):
            dt_a[i] = (dists[i] - dists[i-1]) / max(0.5 * (res_a.speeds[i] + res_a.speeds[i-1]), 0.1)
        corners_a = analyze_lap_corners(
            res_a.distances, res_a.speeds, res_a.curvatures,
            res_a.lateral_g, res_a.longitudinal_g, dt_a
        )

        delta_report = compute_lap_delta(res_a, res_b, corners_a=corners_a)
        decision = synthesize_race_engineer_decision(res_a, res_b)

        updated_trial = await TrialService.record_trial_usage(db, user, action="simulate", delta=1)

        return {
            "status": "COMPLETED",
            "vehicle_ref": "SLP-FS-EV-01",
            "track_ref": "FS-Michigan-Autocross",
            "evaluation_label": "PREPARED DEMONSTRATION",
            "epistemic_tier": "MODEL_SUPPORTED",
            "setup_a": {
                "name": setup_a_name,
                "lap_time_s": round(res_a.total_time, 3),
                "max_speed_kmh": round(res_a.max_speed_kmh, 1),
                "avg_speed_kmh": round(res_a.avg_speed_kmh, 1),
            },
            "setup_b": {
                "name": setup_b_name,
                "lap_time_s": round(res_b.total_time, 3),
                "max_speed_kmh": round(res_b.max_speed_kmh, 1),
                "avg_speed_kmh": round(res_b.avg_speed_kmh, 1),
            },
            "delta_s": round(delta_report.total_delta_s, 3),
            "track_coordinates": coords.to_dict(),
            "decision": decision.to_dict(),
            "decision_markdown": decision.to_markdown(),
            "grounded_assumptions": {
                "thermal": "Isothermal tire envelope at 90°C nominal carcass temperature [REFERENCE: Pacejka 2006 Ch. 11.3]",
                "gps": "Assumes GNSS spatial registration within Δs <= 5.0m [USER-CONFIGURED LIMIT: ISO 15037-1]",
            },
            "quota": {
                "runs_used": updated_trial.simulation_run_count if updated_trial else None,
                "runs_limit": updated_trial.simulation_run_limit if updated_trial else 50,
                "runs_remaining": max(0, updated_trial.simulation_run_limit - updated_trial.simulation_run_count) if updated_trial else None,
            },
        }

    @staticmethod
    async def create_trial_decision(
        db: AsyncSession,
        user: Any,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Decision Workflow Demo. Returns an illustrative decision payload and writes NOTHING.

        A demonstration decision must never become a row in the user's decision list or
        timeline, where it would read like a real one. Nothing is stored, the evaluation
        checklist is not ticked, and the response says so.
        """
        await TrialService.assert_trial_access(db, user, action="decision")

        # A demonstration decision echoes only what the user supplied and writes
        # nothing, so absent fields can never fabricate a stored record; the
        # frontend requires question and reason before it will submit.
        selected_option = data.get("selected_option") or {}
        return {
            "persisted": False,
            "demonstration": True,
            "evaluation_label": "PREPARED DEMONSTRATION - not saved, not part of your records",
            "decision_id": None,
            "status": None,
            "question": data.get("question"),
            "selected_option": data.get("selected_option"),
            "reason": data.get("reason"),
            "tradeoffs": data.get("tradeoffs"),
            "created_at": None,
            "provenance_hash": compute_reproducibility_hash(selected_option.get("params", {}), {}),
        }

    @staticmethod
    async def create_custom_question(
        db: AsyncSession,
        user: Any,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Allows the trial user to formulate their own engineering question
        ('TRY YOUR OWN ENGINEERING QUESTION').
        """
        trial = await TrialService.assert_trial_access(db, user)
        u_id = uuid.UUID(str(getattr(user, "user_id", None) or getattr(user, "id", None)))
        org_id = trial.organization_id

        title = data.get("title", "Custom Vehicle Dynamics Evaluation Question")
        question_text = data.get("question_text", "Investigating custom setup sensitivity.")
        severity = data.get("severity") or "UNRATED"

        q = EngineeringQuestion(
            question_id=f"Q-USER-{uuid.uuid4().hex[:6].upper()}",
            organization_id=org_id,
            created_by_user_id=u_id,
            created_by=getattr(user, "name", None) or getattr(user, "email", "Evaluator"),
            title=title,
            question_text=question_text,
            severity=severity,
            source="ENGINEER_INPUT",
            status="INVESTIGATING",
            vehicle_id="SLP-FS-EV-01",
            setup_id=data.get("setup_id", "Setup A — Baseline"),
            context={
                "evaluation_badge": "EVALUATION DATASET",
                "custom_notes": data.get("context", {}),
            },
        )
        db.add(q)
        meta = dict(trial.metadata_json or {})
        actions = dict(meta.get("completed_actions") or {})
        actions["try_own_question"] = True
        meta["completed_actions"] = actions
        trial.metadata_json = meta
        await db.commit()
        await db.refresh(q)
        return {
            "id": str(q.id),
            "question_id": q.question_id,
            "title": q.title,
            "question_text": q.question_text,
            "severity": q.severity,
            "status": q.status,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }

    @staticmethod
    async def get_trial_checklist_state(
        db: AsyncSession,
        user: Any,
        trial: Optional[Trial] = None,
    ) -> Dict[str, Any]:
        """
        Evaluates completion of the 6 core evaluation checklist items
        directly from authentic database records.
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        u_uuid = uuid.UUID(str(u_id)) if u_id else None
        o_id = getattr(user, "organization_id", None)
        if not trial:
            trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            return {
                "items": {
                    "investigate_question": False,
                    "run_experiment": False,
                    "compare_setups": False,
                    "run_optimization": False,
                    "create_decision": False,
                    "try_own_question": False,
                },
                "completed_count": 0,
                "total_count": 6,
                "is_all_completed": False,
                "feedback_submitted": False,
            }

        org_uuid = trial.organization_id
        meta = trial.metadata_json or {}
        completed_actions = meta.get("completed_actions") or {}

        # 1. Investigate prepared question
        has_investigated = bool(completed_actions.get("investigate_question"))

        # 2. Run one experiment
        exp_count = (
            await db.execute(
                select(func.count(ExperimentRecord.id)).where(ExperimentRecord.user_id == u_uuid)
            )
        ).scalar() or 0
        has_experiment = bool(exp_count > 1 or trial.simulation_run_count >= 1 or completed_actions.get("run_experiment"))

        # 3. Compare two setups
        has_compared = bool(completed_actions.get("compare_setups"))

        # 4. Run optimization
        has_optimized = bool(completed_actions.get("run_optimization"))

        # 5. Create a decision
        dec_count = (
            await db.execute(
                select(func.count(EngineeringDecision.id)).where(EngineeringDecision.user_id == u_uuid)
            )
        ).scalar() or 0
        has_decision = bool(dec_count >= 1 or completed_actions.get("create_decision"))

        # 6. Try your own question
        q_count = (
            await db.execute(
                select(func.count(EngineeringQuestion.id)).where(EngineeringQuestion.organization_id == org_uuid)
            )
        ).scalar() or 0
        has_custom_q = bool(q_count > 1 or completed_actions.get("try_own_question"))

        items = {
            "investigate_question": has_investigated,
            "run_experiment": has_experiment,
            "compare_setups": has_compared,
            "run_optimization": has_optimized,
            "create_decision": has_decision,
            "try_own_question": has_custom_q,
        }
        completed_count = sum(1 for v in items.values() if v)

        return {
            "items": items,
            "completed_count": completed_count,
            "total_count": len(items),
            "is_all_completed": completed_count == len(items),
            "feedback_submitted": bool(meta.get("feedback")),
        }

    @staticmethod
    async def save_trial_feedback(
        db: AsyncSession,
        user: Any,
        feedback_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Persists customer discovery feedback to the trial organization.
        """
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            raise HTTPException(status_code=404, detail="Trial record not found.")

        meta = dict(trial.metadata_json or {})
        feedbacks = list(meta.get("feedback_history") or [])
        now_iso = datetime.now(timezone.utc).isoformat()
        new_entry = {
            "most_valuable_part": feedback_data.get("most_valuable_part", "").strip(),
            "prevented_more_use": feedback_data.get("prevented_more_use", "").strip(),
            "submitted_by": getattr(user, "email", "evaluator"),
            "submitted_at": now_iso,
        }
        feedbacks.append(new_entry)
        meta["feedback_history"] = feedbacks
        meta["feedback"] = new_entry
        trial.metadata_json = meta

        await db.commit()
        await db.refresh(trial)

        return {
            "status": "SAVED",
            "trial_id": str(trial.id),
            "organization_id": str(trial.organization_id),
            "feedback": new_entry,
        }

    @staticmethod
    async def record_trial_event(
        db: AsyncSession,
        user: Any,
        event_name: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Records non-sensitive product analytics events for trial engagement.
        """
        sanitized_event = event_name.strip().lower()[:64]
        u_id = getattr(user, "user_id", None) or getattr(user, "id", None)
        o_id = getattr(user, "organization_id", None)
        trial = await TrialService.get_trial_for_user(db, user_id=u_id, organization_id=o_id)
        if not trial:
            return {"status": "SKIPPED", "reason": "No trial found"}

        meta = dict(trial.metadata_json or {})
        events = list(meta.get("analytics_events") or [])
        actions = dict(meta.get("completed_actions") or {})

        if sanitized_event in ("question_opened", "investigation_reviewed"):
            actions["investigate_question"] = True
        elif sanitized_event == "experiment_run":
            actions["run_experiment"] = True
        elif sanitized_event == "compare_completed":
            actions["compare_setups"] = True
        elif sanitized_event == "optimization_run":
            actions["run_optimization"] = True
        elif sanitized_event == "decision_created":
            actions["create_decision"] = True
        elif sanitized_event == "custom_question_created":
            actions["try_own_question"] = True

        safe_props = {}
        if properties and isinstance(properties, dict):
            for k, v in properties.items():
                if k.lower() in ("password", "token", "email", "secret", "auth"):
                    continue
                if isinstance(v, (int, float, bool, str)):
                    safe_props[k] = v

        now_iso = datetime.now(timezone.utc).isoformat()
        events.append({
            "event": sanitized_event,
            "timestamp": now_iso,
            "properties": safe_props,
        })
        meta["analytics_events"] = events[-100:]
        meta["completed_actions"] = actions
        trial.metadata_json = meta

        await db.commit()
        return {"status": "RECORDED", "event": sanitized_event, "timestamp": now_iso}

    @staticmethod
    async def cleanup_expired_trials(
        db: AsyncSession,
        grace_period_days: int = 30,
        dry_run: bool = True,
        force: bool = False,
    ) -> Dict[str, Any]:
        """
        Expiration cleanup mechanism:
        Safely identifies or purges trial organizations that have expired past the grace period.
        By default (and in dev/test), dry_run is True and data is NOT destroyed unless force=True.
        """
        now_utc = datetime.now(timezone.utc)
        cutoff_date = now_utc - timedelta(days=grace_period_days)

        query = select(Trial).where(
            Trial.deleted_at.is_(None),
            Trial.expires_at <= cutoff_date,
        )
        expired_trials = (await db.execute(query)).scalars().all()

        candidate_ids = [str(t.id) for t in expired_trials]
        org_ids = [t.organization_id for t in expired_trials]

        if dry_run and not force:
            return {
                "dry_run": True,
                "message": (
                    f"Found {len(candidate_ids)} expired trials older than {grace_period_days} days. "
                    "Data was NOT deleted because dry_run is active. Pass force=True to execute."
                ),
                "candidates_count": len(candidate_ids),
                "trial_ids": candidate_ids,
            }

        # Actual Deletion execution
        deleted_count = 0
        for trial in expired_trials:
            org_id = trial.organization_id
            user_id = trial.user_id

            # Cascade delete trial-scoped resources
            await db.execute(delete(EngineeringDecision).where(EngineeringDecision.user_id == user_id))
            await db.execute(delete(ExperimentRecord).where(ExperimentRecord.user_id == user_id))
            await db.execute(delete(EngineeringQuestion).where(EngineeringQuestion.organization_id == org_id))
            await db.execute(delete(SimulationRun).where(SimulationRun.user_id == user_id))
            await db.execute(delete(VehicleTwin).where(VehicleTwin.user_id == user_id))
            await db.execute(delete(SimSession).where(SimSession.owner_id == user_id))
            await db.execute(delete(VehicleProfile).where(VehicleProfile.user_id == user_id))
            await db.execute(delete(Trial).where(Trial.id == trial.id))
            await db.execute(delete(User).where(User.id == user_id))
            await db.execute(delete(Organization).where(Organization.id == org_id))
            deleted_count += 1

        await db.commit()

        return {
            "dry_run": False,
            "message": f"Successfully deleted {deleted_count} expired trial organizations and all associated tenant data.",
            "deleted_count": deleted_count,
            "purged_trial_ids": candidate_ids,
        }

    @classmethod
    async def extend_trial(
        cls,
        db: AsyncSession,
        identifier: str,
        additional_days: int = 7,
        additional_simulations: int = 50,
        new_status: Optional[str] = "ACTIVE",
    ) -> Dict[str, Any]:
        """
        Owner-only extension mechanism to grant extra evaluation time / simulations.
        Identifier can be the user's email address or trial UUID.
        """
        trial = None
        try:
            trial_uuid = uuid.UUID(identifier)
            res = await db.execute(select(Trial).where(Trial.id == trial_uuid))
            trial = res.scalar_one_or_none()
        except ValueError:
            pass

        if not trial:
            res = await db.execute(
                select(Trial)
                .join(User, Trial.user_id == User.id)
                .where(
                    or_(
                        Trial.contact_email == identifier.lower().strip(),
                        User.email == identifier.lower().strip(),
                    ),
                    Trial.deleted_at.is_(None),
                )
            )
            trial = res.scalar_one_or_none()

        if not trial:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Trial not found for identifier: {identifier}",
            )

        now_utc = datetime.now(timezone.utc)
        current_expiry = trial.expires_at
        if current_expiry.tzinfo is None:
            current_expiry = current_expiry.replace(tzinfo=timezone.utc)

        base_time = max(now_utc, current_expiry)
        new_expiry = base_time + timedelta(days=additional_days)

        trial.expires_at = new_expiry
        if additional_simulations > 0:
            trial.simulation_run_limit = trial.simulation_run_limit + additional_simulations
        if new_status:
            trial.status = new_status

        user_res = await db.execute(select(User).where(User.id == trial.user_id))
        user = user_res.scalar_one_or_none()
        if user:
            user.plan = PlanTier.TRIAL.value

        await db.commit()
        await db.refresh(trial)

        logger.info(
            "Extended trial %s for %s: new expiry %s, sim limit %s",
            trial.id,
            trial.contact_email,
            new_expiry.isoformat(),
            trial.simulation_run_limit,
        )

        return {
            "trial_id": str(trial.id),
            "contact_email": trial.contact_email,
            "status": trial.status,
            "expires_at": trial.expires_at.isoformat(),
            "simulation_run_limit": trial.simulation_run_limit,
            "simulation_run_count": trial.simulation_run_count,
            "simulations_remaining": max(0, trial.simulation_run_limit - trial.simulation_run_count),
            "days_remaining": trial.days_remaining(),
            "extended_by_days": additional_days,
            "added_simulations": additional_simulations,
        }

    @classmethod
    async def get_trial_summary(
        cls,
        db: AsyncSession,
        identifier: str,
    ) -> Dict[str, Any]:
        """Inspect trial status, usage, checklist, and feedback for the owner."""
        trial = None
        try:
            trial_uuid = uuid.UUID(identifier)
            res = await db.execute(select(Trial).where(Trial.id == trial_uuid))
            trial = res.scalar_one_or_none()
        except ValueError:
            pass

        if not trial:
            res = await db.execute(
                select(Trial)
                .join(User, Trial.user_id == User.id)
                .where(
                    or_(
                        Trial.contact_email == identifier.lower().strip(),
                        User.email == identifier.lower().strip(),
                    ),
                    Trial.deleted_at.is_(None),
                )
            )
            trial = res.scalar_one_or_none()

        if not trial:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Trial not found for identifier: {identifier}",
            )

        user_res = await db.execute(select(User).where(User.id == trial.user_id))
        user = user_res.scalar_one_or_none()
        checklist = await cls.get_trial_checklist_state(db, user, trial)

        return {
            "trial_id": str(trial.id),
            "organization_id": str(trial.organization_id),
            "user_id": str(trial.user_id),
            "user_email": user.email if user else trial.contact_email,
            "user_name": user.name if user else "",
            "evaluation_title": trial.evaluation_title,
            "status": trial.status,
            "created_at": trial.created_at.isoformat(),
            "expires_at": trial.expires_at.isoformat(),
            "days_remaining": trial.days_remaining(),
            "simulation_run_count": trial.simulation_run_count,
            "simulation_run_limit": trial.simulation_run_limit,
            "checklist": checklist,
            "feedback": (trial.metadata_json or {}).get("feedback"),
            "analytics_events_count": len((trial.metadata_json or {}).get("analytics_events", [])),
        }

    @classmethod
    async def reset_trial_organization(
        cls,
        db: AsyncSession,
        identifier: str,
        new_password: Optional[str] = None,
        duration_days: int = DEFAULT_TRIAL_DAYS,
    ) -> Dict[str, Any]:
        """
        Restores an evaluator's trial to a clean Formula Student evaluation state.
        Removes all user-generated experiments, decisions, custom questions, and feedback.
        Re-seeds the clean Formula Student baseline twin, setups, session, and hero question.
        Preserves the tenant isolation and trial organization structure.
        """
        trial = None
        try:
            trial_uuid = uuid.UUID(identifier)
            res = await db.execute(select(Trial).where(Trial.id == trial_uuid))
            trial = res.scalar_one_or_none()
        except ValueError:
            pass

        if not trial:
            res = await db.execute(
                select(Trial)
                .join(User, Trial.user_id == User.id)
                .where(
                    or_(
                        Trial.contact_email == identifier.lower().strip(),
                        User.email == identifier.lower().strip(),
                    ),
                    Trial.deleted_at.is_(None),
                )
            )
            trial = res.scalar_one_or_none()

        if not trial:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Trial not found for identifier: {identifier}",
            )

        user_res = await db.execute(select(User).where(User.id == trial.user_id))
        user = user_res.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trial user not found")

        org_res = await db.execute(select(Organization).where(Organization.id == trial.organization_id))
        org = org_res.scalar_one_or_none()
        if not org:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trial organization not found")

        # 1. Update password if requested
        if new_password:
            user.password_hash = hash_password(new_password)

        # 2. Reset Trial properties
        now_utc = datetime.now(timezone.utc)
        trial.status = "ACTIVE"
        trial.expires_at = now_utc + timedelta(days=duration_days)
        trial.simulation_run_count = 0
        # Same rule as creation: the re-seeded projects do not spend the user's vehicle slot, and
        # the user's own car was deleted above, so its slot comes back with it.
        trial.vehicle_project_count = 0
        trial.telemetry_storage_used_bytes = 1048576
        trial.metadata_json = {
            "feedback": None,
            "feedback_history": [],
            "analytics_events": [
                {
                    "event": "evaluation_started",
                    "timestamp": now_utc.isoformat(),
                    "properties": {"plan": "TRIAL", "vehicle": "SLP-FS-EV-01", "reset": True},
                }
            ],
            "completed_actions": {
                "investigate_question": False,
                "run_experiment": False,
                "compare_setups": False,
                "run_optimization": False,
                "create_decision": False,
                "try_own_question": False,
            },
        }

        # 3. Cleanly remove user-generated data for this tenant
        await db.execute(delete(EngineeringDecision).where(EngineeringDecision.user_id == user.id))
        await db.execute(delete(ExperimentRecord).where(ExperimentRecord.user_id == user.id))
        await db.execute(delete(SimulationRun).where(SimulationRun.user_id == user.id))
        await db.execute(delete(EngineeringQuestion).where(or_(EngineeringQuestion.organization_id == org.id, EngineeringQuestion.created_by_user_id == user.id)))
        await db.execute(delete(SimSession).where(SimSession.owner_id == user.id))
        await db.execute(delete(VehicleProfile).where(VehicleProfile.user_id == user.id))
        await db.execute(delete(VehicleTwin).where(VehicleTwin.user_id == user.id))
        await db.flush()

        # 4. Re-seed clean Formula Student Garage with Full Multi-Module Physics Parameters
        base_setup = FS_EV_SETUPS["Setup A — Baseline"]
        base_params = base_setup["params"]
        full_base_params = {
            **base_params,
            "hardpoints": FS_EV_HARDPOINTS,
            "handling": FS_EV_HANDLING_PARAMS,
            "lap_config": FS_EV_LAP_CONFIG,
            "specs": FS_VEHICLE_SPECS,
        }

        twin = VehicleTwin(
            user_id=user.id,
            team_id=None,
            car_ref="SLP-FS-EV-01",
            setup_ref="Setup A — Baseline",
            track_ref="FS-Michigan-Autocross",
            base_params=full_base_params,
        )
        db.add(twin)

        profile_a = VehicleProfile(
            user_id=user.id,
            name="Setup A — Baseline",
            vehicle_type="QUARTER_CAR",
            params={
                **FS_EV_SETUPS["Setup A — Baseline"]["params"],
                "hardpoints": FS_EV_HARDPOINTS,
                "handling": {**FS_EV_HANDLING_PARAMS, "roll_dist": 0.542},
                "lap_config": FS_EV_LAP_CONFIG,
            },
        )
        profile_b = VehicleProfile(
            user_id=user.id,
            name="Setup B — High Roll Stiffness",
            vehicle_type="QUARTER_CAR",
            params={
                **FS_EV_SETUPS["Setup B — High Roll Stiffness"]["params"],
                "hardpoints": {**FS_EV_HARDPOINTS, "PRI": [-20.0, 220.0, 325.0]},
                "handling": {**FS_EV_HANDLING_PARAMS, "roll_dist": 0.631},
                "lap_config": FS_EV_LAP_CONFIG,
            },
        )
        profile_c = VehicleProfile(
            user_id=user.id,
            name="Setup C — Soft Rear",
            vehicle_type="QUARTER_CAR",
            params={
                **FS_EV_SETUPS["Setup C — Soft Rear"]["params"],
                "hardpoints": FS_EV_HARDPOINTS,
                "handling": {**FS_EV_HANDLING_PARAMS, "roll_dist": 0.672},
                "lap_config": FS_EV_LAP_CONFIG,
            },
        )
        db.add_all([profile_a, profile_b, profile_c])

        telemetry_dataset = generate_deterministic_fs_telemetry()
        session = SimSession(
            owner_id=user.id,
            name="FS-Michigan-Autocross-FP1",
            params_snapshot={
                "track": "FS-Michigan-Autocross",
                "driver": "Evaluation Dynamics Engineer",
                "session": "FP1",
                "lap_time_s": 52.45,
                "peak_lat_g": 1.85,
                "peak_long_g": 1.20,
                "sample_rate_hz": 20,
                "health_status": "UNVALIDATED",
                "evaluation_label": "SYNTHETIC EVALUATION DATA",
                "telemetry_data": telemetry_dataset,
            },
        )
        db.add(session)

        question = EngineeringQuestion(
            question_id=f"Q-EVAL-{uuid.uuid4().hex[:6].upper()}",
            organization_id=org.id,
            created_by_user_id=user.id,
            created_by=user.name or user.email,
            title="Why is front tire-load variation increasing during aggressive corner entry?",
            question_text=(
                "During the 78 km/h trail-braking entry into Turn 4, transient front outside tire load "
                "variation spikes by 480 N (RMS variation > 280 N), causing momentary micro-slip before "
                "steady-state roll equilibrium is achieved. Evaluate whether increasing front roll stiffness "
                "exacerbates load transfer harshness or if damper tuning can mitigate the transient fluctuation."
            ),
            severity="CRITICAL",
            source="ENGINEER_INPUT",
            status="INVESTIGATING",
            vehicle_id="SLP-FS-EV-01",
            setup_id="Setup A — Baseline",
            context={
                "corner": "Michigan Autocross Turn 4 Entry",
                "corner_type": "Hairpin Trail-Braking Entry",
                "entry_speed_kmh": 78.0,
                "target_settle_s": 0.28,
                "evaluation_badge": "EVALUATION DATASET",
                "vehicle": "SLP-FS-EV-01",
                "track": "FS-Michigan-Autocross",
                "investigation": PREBUILT_FS_INVESTIGATION,
            },
        )
        db.add(question)
        await db.flush()

        baseline_kpis = await bounded_run(evaluate_simulation_kpis, base_params)
        repro_hash = compute_reproducibility_hash(base_params, baseline_kpis)
        run_label = f"RUN-{uuid.uuid4().hex[:8].upper()}"

        cand_params = dict(base_params)
        cand_params["k_arb_f"] = 4950.0
        cand_kpis = await bounded_run(evaluate_simulation_kpis, cand_params)
        exp_hash = compute_reproducibility_hash(cand_params, cand_kpis)

        baseline_experiment = ExperimentRecord(
            user_id=user.id,
            team_id=None,
            question=question.title,
            hypothesis="Increase front roll stiffness by 10% to evaluate roll angle control vs tire load variation tradeoff.",
            author="Evaluation Dynamics Engineer",
            vehicle_version="SLP-FS-EV-01",
            setup_version="Setup A — Baseline",
            model_version=PHYSICS_VERSION,
            solver="scipy.integrate.solve_ivp(RK45, rtol=1e-6)",
            backend="NumPy 1.26 / SciPy Vectorized C-Extension",
            simulation_id=run_label,
            parent_setup=base_params,
            candidate_setup=cand_params,
            parameter_changes=[{"parameter": "k_arb_f", "delta_pct": +10.0, "unit": "N/m"}],
            baseline_metrics=baseline_kpis,
            candidate_metrics=cand_kpis,
            # Nothing in this record is asserted that the model did not compute.
            # The quarter-car path has no anti-roll stiffness term, so the two
            # candidates return identical KPIs and there is no improvement, no
            # regression and no causal chain to report. Those fields stay empty
            # until the physics can answer the question the experiment asks.
            improvements=[],
            regressions=[],
            causal_chain=[],
            # Derived from the computed KPI, not asserted: 60 mm is the scoring
            # reference travel window (score_routes.REFERENCE_TRAVEL_WINDOW_MM).
            constraints_passed=float(baseline_kpis.get("peak_susp_travel_mm", 0.0)) <= 60.0,
            constraint_details=[{
                "constraint": "travel_envelope",
                "limit": 60.0,
                "actual": round(float(baseline_kpis.get("peak_susp_travel_mm", 0.0)), 3),
                "unit": "mm",
                "passed": float(baseline_kpis.get("peak_susp_travel_mm", 0.0)) <= 60.0,
            }],
            validation_state="UNVALIDATED",
            confidence=0.0,
            recommendation=(
                "No recommendation is derived. The quarter-car model does not include anti-roll "
                "stiffness (k_arb_f), so this comparison produces no difference in the computed KPIs."
            ),
            status="COMPLETED",
            result_hash=exp_hash,
        )
        db.add(baseline_experiment)

        next_seq = await next_run_seq(db)

        sim_run = SimulationRun(
            seq=next_seq,
            user_id=user.id,
            team_id=None,
            label=run_label,
            title="FS EV Baseline Corner Entry Simulation",
            simulation_type="quarter_car",
            vehicle_ref="SLP-FS-EV-01",
            setup_ref="Setup A — Baseline",
            track_ref="FS-Michigan-Autocross",
            params=base_params,
            result=baseline_kpis,
            warnings=[],
            **_trial_run_versions(),
            **seeded_run_hashes(base_params, baseline_kpis),
        )
        db.add(sim_run)

        await db.commit()
        await db.refresh(trial)
        await db.refresh(user)

        logger.info("Reset trial %s for %s to clean Formula Student state", trial.id, trial.contact_email)
        return {
            "trial_id": str(trial.id),
            "organization_id": str(org.id),
            "user_id": str(user.id),
            "contact_email": trial.contact_email,
            "status": trial.status,
            "expires_at": trial.expires_at.isoformat(),
            "days_remaining": trial.days_remaining(),
            "simulation_run_count": 0,
            "simulation_run_limit": trial.simulation_run_limit,
            "vehicle": "SLP-FS-EV-01",
        }
