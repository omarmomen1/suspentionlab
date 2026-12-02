"""
backend/api/routes/decision_loop_routes.py
===========================================
SuspensionLab PRO — Phase 3K Engineering Decision Loop API Routes.

Exposes the full executable 15-stage workflow:
    TRACK SESSION → TELEMETRY → DETECTION → QUESTION → EVIDENCE → HYPOTHESIS →
    EXPERIMENT → SIMULATION → COMPARISON → OPTIMIZATION → BLIND VALIDATION →
    DECISION → APPROVAL → TIMELINE → NEXT TRACK SESSION

Also exposes the authoritative Failure UX Diagnostics endpoint for all 8 failure modes.
"""
from __future__ import annotations

from suspensionlab.physics.vnv.framework import PHYSICS_VERSION
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import require_permission, UserContext
from suspensionlab.backend.security.permissions import Permission
from suspensionlab.backend.services.engineering_decision_loop_service import (
    EngineeringDecisionLoopService,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/decision-loop", tags=["engineering-decision-loop"])


# ── Request Models ─────────────────────────────────────────────────────────────

class CreateTrackSessionRequest(BaseModel):
    session_number: int = Field(..., description="Sequential track session number")
    session_code: Optional[str] = Field(..., description="Unique session code")
    track_name: str = Field(..., description="Track name")
    vehicle_id: str = Field(..., description="Vehicle identifier")
    setup_id: str = Field(..., description="Baseline setup identifier")
    telemetry_channels: Optional[Dict[str, List[float]]] = None
    duration_s: Optional[float] = Field(None, ge=0.0, description="Defaults to the span of the time channel")


class DetectAnomalyRequest(BaseModel):
    session_code: str = Field(..., description="Source telemetry session code")
    investigation_number: int = Field(..., description="Investigation sequence number")
    detection_type: str = Field(...)
    expected_peak_lat_g: float = Field(..., gt=0, description="Expected peak lateral g, supplied by the engineer")


class CreateLoopQuestionRequest(BaseModel):
    investigation_code: str = Field(..., description="Linked investigation code")
    question_number: int = Field(..., description="Question sequence number")
    question_text: str = Field("", description="Engineering question for the current session")
    vehicle_id: Optional[str] = None
    setup_id: Optional[str] = None


class CreateLoopExperimentRequest(BaseModel):
    question_id: str = Field(..., description="Linked question identifier")
    experiment_number: int = Field(..., description="Experiment sequence number")
    hypothesis: Optional[str] = None
    parent_setup: Dict[str, float] = Field(..., description="Full parent setup the change is measured against")
    changed_parameters: Dict[str, float] = Field(...)
    unchanged_parameters: Optional[Dict[str, Any]] = None
    expected_effect: Optional[str] = None
    constraints: Optional[List[Dict[str, Any]]] = None


class ExecuteLoopSimulationRequest(BaseModel):
    experiment_code: str = Field(..., description="Originating experiment code")
    simulation_number: int = Field(..., description="Sequential simulation run number")
    params: Optional[Dict[str, Any]] = None


class CompareLoopSetupsRequest(BaseModel):
    comparison_number: int = Field(..., description="Comparison sequence number")
    baseline_setup_id: str = Field(...)
    baseline_simulation_run_id: str = Field(...)
    candidate_setup_id: str = Field(...)
    simulation_run_id: str = Field(...)
    measured_session_code: Optional[str] = None


class RunLoopOptimizationRequest(BaseModel):
    experiment_code: str = Field(...)
    optimization_number: int = Field(...)
    base_params: Dict[str, float] = Field(..., description="m_s, m_u, k_s, c, k_t, MR")
    sweep_ranges: Dict[str, List[float]] = Field(..., description="[min, max] per design variable")
    objective: Optional[str] = "MINIMIZE_PEAK_TRANSMISSIBILITY"
    design_variables: Optional[List[str]] = None
    sweep_steps: int = Field(..., ge=3, le=10)


class ExecuteBlindValidationRequest(BaseModel):
    validation_number: int = Field(...)
    setup_id: str = Field(...)
    telemetry_session_code: str = Field(...)
    predicted_lat_g: List[float] = Field(..., description="Model prediction per recorded sample")
    decision_id: Optional[str] = None


class CreateLoopDecisionRequest(BaseModel):
    decision_number: int = Field(...)
    selected_setup_id: str = Field(...)
    question: str = Field(...)
    reason: str = Field(...)
    candidates: List[Dict[str, Any]] = Field(...)
    selected_option: Dict[str, Any] = Field(...)
    tradeoffs: Optional[List[Dict[str, Any]]] = None
    risks: Optional[List[str]] = None
    simulation_run_id: Optional[str] = None
    validation_code: Optional[str] = None
    telemetry_session_code: Optional[str] = None
    model_version: Optional[str] = PHYSICS_VERSION


class ApproveLoopDecisionRequest(BaseModel):
    decision_code: str = Field(...)
    approval_number: int = Field(...)
    approver_name: str = Field("", description="Approver full name")
    approver_role: str = Field(..., description="Approver role as stated by the approver")
    notes: Optional[str] = ""


class FailureDiagnosticRequest(BaseModel):
    failure_mode: str = Field(..., description="solver failure | invalid telemetry | extrapolated physics | optimizer failure | validation failure | missing provenance | stale model | external solver unavailable")
    context: Optional[Dict[str, Any]] = None


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.post("/track-session", status_code=status.HTTP_201_CREATED)
async def create_track_session_endpoint(
    req: CreateTrackSessionRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 1 & 2: Ingest real Track Session with multi-channel telemetry."""
    try:
        return await EngineeringDecisionLoopService.create_track_session(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            session_number=req.session_number,
            session_code=req.session_code,
            track_name=req.track_name,
            vehicle_id=req.vehicle_id,
            setup_id=req.setup_id,
            telemetry_channels=req.telemetry_channels,
            duration_s=req.duration_s,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed creating track session: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/detect", status_code=status.HTTP_201_CREATED)
async def detect_anomaly_endpoint(
    req: DetectAnomalyRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 3: Run anomaly detection and raise Investigation."""
    try:
        return await EngineeringDecisionLoopService.detect_anomaly(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            session_id_or_code=req.session_code,
            investigation_number=req.investigation_number,
            detection_type=req.detection_type,
            expected_peak_lat_g=req.expected_peak_lat_g,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed detecting anomaly: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/question", status_code=status.HTTP_201_CREATED)
async def create_question_endpoint(
    req: CreateLoopQuestionRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 4: Create traceable Engineering Question linked to Investigation."""
    try:
        return await EngineeringDecisionLoopService.create_engineering_question(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            investigation_code=req.investigation_code,
            question_number=req.question_number,
            question_text=req.question_text,
            vehicle_id=req.vehicle_id,
            setup_id=req.setup_id,
            author=user.name or user.email or str(user.user_id),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed creating engineering question: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.get("/evidence/{question_id}")
async def gather_evidence_endpoint(
    question_id: str,
    previous_session: Optional[str] = Query(None),
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 5: Gather actual multi-source evidence (telemetry, sim, setup, residuals, diff)."""
    try:
        return await EngineeringDecisionLoopService.gather_evidence(
            db=db,
            question_id=question_id,
            previous_session_code=previous_session,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed gathering evidence: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/experiment", status_code=status.HTTP_201_CREATED)
async def create_experiment_endpoint(
    req: CreateLoopExperimentRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 6 & 7: Formulate Experiment with hypothesis, changed/unchanged params, and constraints."""
    try:
        return await EngineeringDecisionLoopService.create_experiment(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            question_id=req.question_id,
            experiment_number=req.experiment_number,
            hypothesis=req.hypothesis or "",
            parent_setup=req.parent_setup,
            changed_parameters=req.changed_parameters,
            unchanged_parameters=req.unchanged_parameters,
            expected_effect=req.expected_effect,
            constraints=req.constraints,
            author=user.name or user.email or str(user.user_id),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed creating experiment: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/simulate", status_code=status.HTTP_201_CREATED)
async def execute_simulation_endpoint(
    req: ExecuteLoopSimulationRequest,
    user: UserContext = Depends(require_permission(Permission.SIMULATION_RUN)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 8: Execute real physics solver (quarter-car ODE & handling model)."""
    try:
        return await EngineeringDecisionLoopService.execute_simulation(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            experiment_code=req.experiment_code,
            simulation_number=req.simulation_number,
            params=req.params,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed executing simulation: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/compare", status_code=status.HTTP_201_CREATED)
async def compare_setups_endpoint(
    req: CompareLoopSetupsRequest,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 9: Deep setup comparison showing baseline, candidate, measured, delta, uncertainty, and validity."""
    try:
        return await EngineeringDecisionLoopService.compare_setups(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            comparison_number=req.comparison_number,
            baseline_setup_id=req.baseline_setup_id,
            candidate_setup_id=req.candidate_setup_id,
            simulation_run_id=req.simulation_run_id,
            measured_session_code=req.measured_session_code,
            baseline_simulation_run_id=req.baseline_simulation_run_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed comparing setups: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/optimize", status_code=status.HTTP_201_CREATED)
async def run_optimization_endpoint(
    req: RunLoopOptimizationRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 10: Run simulation-driven optimization calling the real simulation engine."""
    try:
        return await EngineeringDecisionLoopService.run_optimization(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            experiment_code=req.experiment_code,
            optimization_number=req.optimization_number,
            base_params=req.base_params,
            sweep_ranges=req.sweep_ranges,
            objective=req.objective or "MINIMIZE_PEAK_TRANSMISSIBILITY",
            design_variables=req.design_variables,
            sweep_steps=req.sweep_steps,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed running optimization: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/validate", status_code=status.HTTP_201_CREATED)
async def execute_blind_validation_endpoint(
    req: ExecuteBlindValidationRequest,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 11: Execute strict out-of-sample blind validation with zero data leakage."""
    try:
        return await EngineeringDecisionLoopService.execute_blind_validation(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            setup_id=req.setup_id,
            telemetry_session_code=req.telemetry_session_code,
            validation_number=req.validation_number,
            predicted_lat_g=req.predicted_lat_g,
            decision_id=req.decision_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed executing blind validation: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/decision", status_code=status.HTTP_201_CREATED)
async def create_decision_endpoint(
    req: CreateLoopDecisionRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 12: Record formal immutable Engineering Decision Record."""
    try:
        return await EngineeringDecisionLoopService.create_engineering_decision(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            decision_number=req.decision_number,
            selected_setup_id=req.selected_setup_id,
            question=req.question,
            reason=req.reason,
            candidates=req.candidates,
            selected_option=req.selected_option,
            tradeoffs=req.tradeoffs,
            risks=req.risks,
            simulation_run_id=req.simulation_run_id,
            validation_code=req.validation_code,
            telemetry_session_code=req.telemetry_session_code,
            author=user.name or user.email or str(user.user_id),
            model_version=req.model_version or PHYSICS_VERSION,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed creating engineering decision: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/approve", status_code=status.HTTP_200_OK)
async def approve_decision_endpoint(
    req: ApproveLoopDecisionRequest,
    user: UserContext = Depends(require_permission(Permission.SETUP_APPROVE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 13: Execute mandatory human approval with HMAC-SHA256 signature."""
    try:
        return await EngineeringDecisionLoopService.approve_decision(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            decision_code=req.decision_code,
            approval_number=req.approval_number,
            approver_name=req.approver_name,
            approver_role=req.approver_role,
            notes=req.notes or "Approved following blind holdout validation.",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed approving decision: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.get("/reconstruct/{identifier}")
async def reconstruct_lineage_endpoint(
    identifier: str,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """Stage 14: Reconstruct complete 11-step lineage chain months later from any identifier."""
    try:
        return await EngineeringDecisionLoopService.reconstruct_complete_lineage(
            db=db,
            identifier=identifier,
            caller_user_id=str(user.user_id),
            caller_team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            enforce_scope=True,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Failed reconstructing lineage: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.post("/diagnose-failure")
async def diagnose_failure_endpoint(
    req: FailureDiagnosticRequest,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
):
    """
    Requirement 11: Authoritative Failure UX Diagnostics.
    Returns the 5 required sections for all 8 failure modes:
    WHAT FAILED, WHY, WHAT REMAINS VALID, WHAT CANNOT BE CLAIMED, WHAT CAN BE DONE NEXT.
    """
    diagnostic = EngineeringDecisionLoopService.diagnose_failure(
        failure_mode=req.failure_mode,
        context=req.context,
    )
    return diagnostic.to_dict()


# ── Phase 3K.1 Authentic Case Endpoints ────────────────────────────────────────

class Phase3K1AuditRequest(BaseModel):
    candidate_parameters: List[str] = Field(default_factory=lambda: ["anti_roll_bar_front", "damper_bump_front"])
    telemetry_window_s: List[float] = Field(default_factory=lambda: [39.0, 42.0])
    force_flat_signal: bool = False


@router.post("/phase3k1/execute", status_code=status.HTTP_201_CREATED)
async def execute_phase3k1_case_endpoint(
    approver_name: str = Query(...),
    approver_role: str = Query(...),
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Phase 3K.1: Executes the complete end-to-end authentic engineering decision case
    on the Stanford VW Golf VII GTI Performance dataset at Thunderhill Raceway Park.
    """
    from suspensionlab.backend.services.phase3k1_case_service import Phase3K1CaseService
    try:
        bundle = await Phase3K1CaseService.execute_end_to_end_case(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            approver_name=approver_name,
            approver_role=approver_role,
        )
        Phase3K1CaseService.export_case_json(bundle)
        return bundle
    except Exception as exc:
        logger.error("Phase 3K.1 case execution failed: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.get("/phase3k1/case")
async def get_phase3k1_case_manifest(
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
):
    """
    Phase 3K.1: Retrieves the exported authentic engineering case JSON manifest.
    """
    from suspensionlab.backend.services.phase3k1_case_service import Phase3K1CaseService
    case_path = Path("data/phase3k1_engineering_case.json")
    if not case_path.exists():
        raise HTTPException(status_code=404, detail="Phase 3K.1 case JSON not yet generated. Execute /execute first.")
    with open(case_path, "r", encoding="utf-8") as f:
        return json.load(f)


@router.post("/phase3k1/audit-observability")
async def audit_observability_endpoint(
    req: Phase3K1AuditRequest,
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
):
    """
    Phase 3K.1: Evaluates whether telemetry data contains sufficient dynamical excitation
    to identify candidate parameters. Returns UNIDENTIFIABLE / UNSUPPORTED if not.
    """
    from suspensionlab.backend.services.phase3k1_case_service import Phase3K1CaseService
    t_win = (req.telemetry_window_s[0], req.telemetry_window_s[1]) if len(req.telemetry_window_s) >= 2 else (39.0, 42.0)
    audit = Phase3K1CaseService.audit_observability_and_excitation(
        candidate_parameters=req.candidate_parameters,
        telemetry_window_s=t_win,
        force_flat_signal=req.force_flat_signal,
    )
    return audit


@router.get("/phase3k1/reconstruct/{decision_code}")
async def reconstruct_phase3k1_lineage(
    decision_code: str = "DEC-P3K1-01",
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Phase 3K.1: Reconstructs the complete 12-step backward chain from Decision ID
    back to dataset provenance and model version.
    """
    from suspensionlab.backend.services.phase3k1_case_service import Phase3K1CaseService
    try:
        return await Phase3K1CaseService.reconstruct_complete_lineage(db=db, decision_code=decision_code)
    except (LookupError, FileNotFoundError) as exc:
        logger.warning("Phase 3K.1 lineage unavailable for %s: %s", decision_code, exc)
        raise HTTPException(status_code=404, detail="No Phase 3K.1 lineage is available for this decision code.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


# ── Phase 3L Setup Engineering Endpoints ─────────────────────────────────────

@router.post("/phase3l/execute")
async def execute_phase3l_workflow_endpoint(
    approver_name: str = Query(..., description="Approver full name"),
    approver_role: str = Query(..., description="Approver role as stated by the approver"),
    user: UserContext = Depends(require_permission(Permission.SETUP_CREATE)),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Phase 3L: Executes the complete end-to-end setup engineering & causal experimentation workflow.
    """
    from suspensionlab.backend.services.phase3l_setup_engineering_service import Phase3LSetupEngineeringService
    try:
        bundle = await Phase3LSetupEngineeringService.execute_full_workflow(
            db=db,
            user_id=str(user.user_id),
            team_id=str(user.team_id) if getattr(user, "team_id", None) else None,
            approver_name=approver_name,
            approver_role=approver_role,
        )
        Phase3LSetupEngineeringService.export_manifest(bundle)
        return bundle
    except Exception as exc:
        logger.error("Phase 3L workflow execution failed: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error. The details have been logged server-side.")


@router.get("/phase3l/manifest")
async def get_phase3l_manifest_endpoint(
    user: UserContext = Depends(require_permission(Permission.VEHICLE_READ)),
):
    """
    Phase 3L: Retrieves exported setup engineering JSON manifest.
    """
    manifest_path = Path("data/phase3l_setup_engineering_manifest.json")
    if not manifest_path.exists():
        raise HTTPException(status_code=404, detail="Phase 3L manifest not found. Execute /phase3l/execute first.")
    with open(manifest_path, "r", encoding="utf-8") as f:
        return json.load(f)


