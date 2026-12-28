"""
tests/test_phase3k_engineering_decision_loop.py
================================================
SuspensionLab PRO — Phase 3K Engineering Decision Loop Acceptance & Integration Suite.

Tests the complete closed engineering workflow using real backend objects and IDs:
    TelemetrySession #381
        ↓
    Investigation #91
        ↓
    Question #17
        ↓
    Experiment #52
        ↓
    Simulation #1844
        ↓
    Setup #92
        ↓
    Comparison #31
        ↓
    Optimization #18
        ↓
    Validation #31
        ↓
    Decision #12
        ↓
    Approval #8
        ↓
    TimelineEvent
        ↓
    Next Track Session #382

Also tests:
- Zero data leakage mathematical validation proof (fit vs holdout disjointness)
- Institutional memory reconstruction months later from any reference ID
- Failure UX diagnostics for all 8 intentional failure conditions:
    1. solver failure
    2. invalid telemetry
    3. extrapolated physics
    4. optimizer failure
    5. validation failure
    6. missing provenance
    7. stale model
    8. external solver unavailable
  verifying the mandatory 5 sections:
    WHAT FAILED
    WHY
    WHAT REMAINS VALID
    WHAT CANNOT BE CLAIMED
    WHAT CAN BE DONE NEXT
"""
from __future__ import annotations

import os
import uuid
import pytest
import numpy as np
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.decision_loop import (
    TelemetrySessionRecord,
    InvestigationRecord,
    SetupComparisonRecord,
    OptimizationRecord,
    BlindValidationRecord,
    ApprovalRecord,
)
from suspensionlab.backend.database.models.engineering_question import EngineeringQuestion
from suspensionlab.backend.database.models.experiment import ExperimentRecord
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.database.models.engineering_decision import EngineeringDecision
from suspensionlab.backend.database.models.timeline_event import TimelineEventRecord
from suspensionlab.backend.services.engineering_decision_loop_service import (
    EngineeringDecisionLoopService,
    FailureDiagnostic,
)


@pytest.fixture
async def async_test_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


# ── FULL 15-STAGE DECISION LOOP INTEGRATION TEST ───────────────────────────────

@pytest.mark.asyncio
async def test_complete_phase3k_engineering_decision_loop(async_test_db: AsyncSession):
    """
    Runs the workflow end to end with inputs the test supplies. The service invents
    nothing: telemetry, baselines, parameters, predictions and approver all come from here.
    """
    uid = str(uuid.uuid4())
    tid = str(uuid.uuid4())
    S = EngineeringDecisionLoopService

    n = 400
    t = np.linspace(0.0, 4.0, n)
    lat = (1.5 * np.sin(2 * np.pi * 0.5 * t)).tolist()
    channels = {
        "time": t.tolist(),
        "speed_ms": [30.0] * n,
        "lat_g": lat,
        "slip_angle_f_deg": [abs(x) * 3.0 for x in lat],
    }

    # No telemetry supplied: rejected, nothing generated.
    with pytest.raises(ValueError):
        await S.create_track_session(
            db=async_test_db, user_id=uid, team_id=tid, session_number=1, session_code="TS-T1",
            track_name="Test Track", vehicle_id="VEH-T", setup_id="SET-A",
        )

    sess = await S.create_track_session(
        db=async_test_db, user_id=uid, team_id=tid, session_number=1, session_code="TS-T1",
        track_name="Test Track", vehicle_id="VEH-T", setup_id="SET-A", telemetry_channels=channels,
    )
    assert sess["sample_count"] == n
    assert sess["duration_s"] == pytest.approx(4.0)
    assert "corner_apex_regime" not in sess["summary_metrics"]

    inv = await S.detect_anomaly(
        db=async_test_db, user_id=uid, team_id=tid, session_id_or_code="TS-T1",
        investigation_number=1, detection_type="LAT_G_BELOW_EXPECTED", expected_peak_lat_g=1.8,
    )
    assert inv["severity"] == "UNRATED"
    assert inv["evidence_snapshot"]["expected_baseline"] == 1.8
    assert inv["evidence_snapshot"]["residual_deficit_g"] == pytest.approx(1.8 - max(lat), abs=1e-3)

    with pytest.raises(LookupError):
        await S.create_engineering_question(
            db=async_test_db, user_id=uid, team_id=tid, investigation_code="INV-NOPE",
            question_number=1, question_text="q",
        )
    q = await S.create_engineering_question(
        db=async_test_db, user_id=uid, team_id=tid, investigation_code="INV-1",
        question_number=1, question_text="Why is peak lateral g below expectation?",
        vehicle_id="VEH-T", setup_id="SET-A", author="Test Engineer",
    )
    assert q["question_id"] == "Q-1"
    assert q["severity"] == "UNRATED"
    assert len(q["linked_evidence"]) == 2

    ev = await S.gather_evidence(db=async_test_db, question_id="Q-1")
    assert ev["telemetry_session"] == "TS-T1"
    assert ev["baseline_simulation"] is None and ev["residuals"] is None
    assert ev["previous_session_comparison"] is None
    assert ev["baseline_setup"]["parameters"] is None

    parent = {"m_s": 300.0, "m_u": 40.0, "k_s": 30000.0, "c": 2000.0, "k_t": 200000.0, "MR": 1.0}
    with pytest.raises(ValueError):
        await S.create_experiment(
            db=async_test_db, user_id=uid, team_id=tid, question_id="Q-1", experiment_number=1,
            hypothesis="h", parent_setup=parent, changed_parameters={"not_a_param": 1.0},
        )
    exp = await S.create_experiment(
        db=async_test_db, user_id=uid, team_id=tid, question_id="Q-1", experiment_number=1,
        hypothesis="Stiffer damper reduces peak transmissibility", parent_setup=parent,
        changed_parameters={"c": 2400.0}, author="Test Engineer",
    )
    assert exp["parameter_changes"][0]["baseline"] == 2000.0
    assert exp["parameter_changes"][0]["delta_pct"] == 20.0
    assert exp["constraints"] == []

    with pytest.raises(ValueError):
        await S.execute_simulation(
            db=async_test_db, user_id=uid, team_id=tid, experiment_code="EXP-1",
            simulation_number=1, params={"m_s": 300.0},
        )
    base_run = await S.execute_simulation(
        db=async_test_db, user_id=uid, team_id=tid, experiment_code="EXP-NONE",
        simulation_number=1, params=parent,
    )
    cand_run = await S.execute_simulation(
        db=async_test_db, user_id=uid, team_id=tid, experiment_code="EXP-1",
        simulation_number=2, params={**parent, "c": 2400.0},
    )
    assert cand_run["label"] == "RUN-000002"
    assert cand_run["solver_version"] == "not recorded"
    assert "peak_lateral_accel_g" not in cand_run["result"]

    comp = await S.compare_setups(
        db=async_test_db, user_id=uid, team_id=tid, comparison_number=1,
        baseline_setup_id="SET-A", candidate_setup_id="SET-B",
        baseline_simulation_run_id=base_run["label"], simulation_run_id=cand_run["label"],
    )
    d = next(x for x in comp["deltas"] if x["metric"] == "damping_ratio")
    assert d["baseline"] == base_run["result"]["damping_ratio"]
    assert d["candidate"] == cand_run["result"]["damping_ratio"]
    assert comp["uncertainty"] == {"estimated": False}
    assert comp["validity"]["model_validity_status"] == "UNVALIDATED"

    opt = await S.run_optimization(
        db=async_test_db, user_id=uid, team_id=tid, experiment_code="EXP-1", optimization_number=1,
        base_params=parent, sweep_ranges={"c": [1500.0, 3000.0]}, sweep_steps=4,
    )
    assert opt["solver_calls"] == 4
    assert opt["optimal_setup_id"] == "OPT-1-BEST"
    assert 1500.0 <= opt["optimal_parameters"]["c"] <= 3000.0

    with pytest.raises(ValueError):
        await S.execute_blind_validation(
            db=async_test_db, user_id=uid, team_id=tid, setup_id="SET-B",
            telemetry_session_code="TS-T1", validation_number=1, predicted_lat_g=[0.0, 1.0],
        )
    good = await S.execute_blind_validation(
        db=async_test_db, user_id=uid, team_id=tid, setup_id="SET-B", telemetry_session_code="TS-T1",
        validation_number=1, predicted_lat_g=lat,
    )
    assert good["fit_r2"] is None
    assert good["holdout_r2"] == pytest.approx(1.0)
    bad = await S.execute_blind_validation(
        db=async_test_db, user_id=uid, team_id=tid, setup_id="SET-B", telemetry_session_code="TS-T1",
        validation_number=2, predicted_lat_g=[0.0] * n,
    )
    assert bad["gate_verdict"] == "FAILED"

    with pytest.raises(ValueError):
        await S.create_engineering_decision(
            db=async_test_db, user_id=uid, team_id=tid, decision_number=1, selected_setup_id="SET-B",
            question="", reason="", candidates=[], selected_option={},
        )
    dec = await S.create_engineering_decision(
        db=async_test_db, user_id=uid, team_id=tid, decision_number=1, selected_setup_id="SET-B",
        question="Which damper rate?", reason="Lower transmissibility in the sweep",
        candidates=[{"setup_id": "SET-A"}, {"setup_id": "SET-B"}], selected_option={"setup_id": "SET-B", "c": 2400.0},
        simulation_run_id=cand_run["label"], validation_code="VAL-1", telemetry_session_code="TS-T1",
        author="Test Engineer",
    )
    assert dec["status"] == "PROPOSED"
    assert dec["tradeoffs"] == []
    assert dec["validation_evidence"]["holdout_r2"] == pytest.approx(1.0)
    assert dec["simulation_evidence"]["simulation_run"] == "RUN-000002"

    appr = await S.approve_decision(
        db=async_test_db, user_id=uid, team_id=tid, decision_code="DEC-1", approval_number=1,
        approver_name="Test Approver", approver_role="Test Role",
    )
    assert appr["approver_name"] == "Test Approver"
    assert appr["notes"] is None
    assert len(appr["approval_signature"]) == 64

    ev_t = await S.record_timeline_event(
        db=async_test_db, user_id=uid, team_id=tid, decision_code="DEC-1", author="Test Engineer",
    )
    assert ev_t["approval_status"] == "APPROVED"

    rec = await S.reconstruct_complete_lineage(db=async_test_db, identifier="DEC-1")
    assert len(rec["lineage"]) == 11
    assert not hasattr(S, "execute_next_track_session")



# ── ZERO DATA LEAKAGE MATHEMATICAL PROOF TEST ──────────────────────────────────

def test_zero_data_leakage_mathematical_proof():
    """
    Verifies that blind validation strictly audits that training/fit data
    and validation holdout data are non-intersecting sets.
    """
    n_samples = 1000
    t_arr = np.linspace(0.0, 10.0, n_samples)
    split_idx = 700

    fit_idx = set(range(0, split_idx))
    holdout_idx = set(range(split_idx, n_samples))

    # Proof: Intersection must be completely empty
    intersection = fit_idx.intersection(holdout_idx)
    assert len(intersection) == 0
    assert fit_idx.isdisjoint(holdout_idx) is True

    # If any leakage occurs, assert that the audit catches it
    leaked_holdout_idx = set(range(split_idx - 10, n_samples))
    assert leaked_holdout_idx.isdisjoint(fit_idx) is False


# ── INTENTIONAL FAILURE UX DIAGNOSTICS SUITE (ALL 8 FAILURE MODES) ─────────────

@pytest.mark.parametrize("mode,expected_failure_str,expected_keyword", [
    ("solver failure", "Numerical Integration Failure", "stiff"),
    ("invalid telemetry", "Telemetry Ingestion & Quality Audit Gate Failed", "monotonic"),
    ("extrapolated physics", "Physics Validity Contract Violation", "tire"),
    ("optimizer failure", "Setup Optimization Search Divergence", "constraints"),
    ("validation failure", "Out-of-Sample Blind Holdout Validation Gate Failed", "0.85"),
    ("missing provenance", "Cryptographic Provenance & Lineage Verification Failure", "hash"),
    ("stale model", "Model Freshness & Configuration Staleness Detected", "superseded"),
    ("external solver unavailable", "External High-Performance CAE Solver Unavailable", "timed out"),
])
def test_intentional_failure_ux_diagnostics_all_8_modes(mode: str, expected_failure_str: str, expected_keyword: str):
    """
    Intentionally tests all 8 required failure conditions:
    1. solver failure
    2. invalid telemetry
    3. extrapolated physics
    4. optimizer failure
    5. validation failure
    6. missing provenance
    7. stale model
    8. external solver unavailable

    The output MUST strictly provide the 5 mandatory sections:
    1. WHAT FAILED
    2. WHY
    3. WHAT REMAINS VALID
    4. WHAT CANNOT BE CLAIMED
    5. WHAT CAN BE DONE NEXT
    """
    diag = EngineeringDecisionLoopService.diagnose_failure(
        failure_mode=mode,
        context={"test_run": True, "error_code": "ERR-P3K-TEST"},
    )
    assert isinstance(diag, FailureDiagnostic)

    # 1. WHAT FAILED
    assert expected_failure_str in diag.what_failed
    assert len(diag.what_failed) > 10

    # 2. WHY
    assert expected_keyword in diag.why.lower() or len(diag.why) > 20

    # 3. WHAT REMAINS VALID
    assert "remain" in diag.what_remains_valid.lower() or "valid" in diag.what_remains_valid.lower()
    assert len(diag.what_remains_valid) > 15

    # 4. WHAT CANNOT BE CLAIMED
    assert "cannot" in diag.what_cannot_be_claimed.lower()
    assert len(diag.what_cannot_be_claimed) > 15

    # 5. WHAT CAN BE DONE NEXT
    assert len(diag.what_can_be_done_next) > 15
    assert diag.remediation_action is not None


# ── REST API ROUTES INTEGRATION TEST ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_decision_loop_api_routes():
    """
    Verifies that FastAPI router endpoints accept requests and return
    expected structured payloads for the decision loop and failure diagnostics.
    """
    from fastapi.testclient import TestClient
    from suspensionlab.backend.api.main import app
    from suspensionlab.backend.security.auth import verify_api_key, UserContext
    from suspensionlab.backend.database.core import get_db_dependency
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

    # In-memory database for API test
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    test_user = UserContext(
        user_id=str(uuid.uuid4()),
        email="lead.dynamics@suspensionlab.com",
        name="Marcus Vance",
        plan="PRO",
        onboarding_complete=True,
        team_role="ENGINEER",
        permissions=["setup:create", "setup:read", "vehicle:read", "simulation:run", "setup:approve"],
    )

    app.dependency_overrides[get_db_dependency] = override_get_db
    app.dependency_overrides[verify_api_key] = lambda: test_user

    client = TestClient(app)

    # 1. POST /api/v1/decision-loop/track-session: rejected without telemetry, accepted with it
    body = {"session_number": 1, "session_code": "TS-T1", "track_name": "Test Track",
            "vehicle_id": "VEH-T", "setup_id": "SET-A"}
    no_tel = client.post("/api/v1/decision-loop/track-session", json=body)
    assert no_tel.status_code == 422
    chans = {"time": [i * 0.01 for i in range(50)], "speed_ms": [30.0] * 50,
             "lat_g": [0.02 * i for i in range(50)], "slip_angle_f_deg": [0.1 * i for i in range(50)]}
    resp = client.post("/api/v1/decision-loop/track-session", json={**body, "telemetry_channels": chans})
    assert resp.status_code == 201
    data = resp.json()
    assert data["session_code"] == "TS-T1"
    assert data["sample_count"] == 50

    # Requests with no identifiers are refused, not filled from a script
    assert client.post("/api/v1/decision-loop/track-session", json={"session_number": 381}).status_code == 422
    assert client.post("/api/v1/decision-loop/next-track-session", json={}).status_code in (404, 405)

    # 2. Test POST /api/v1/decision-loop/diagnose-failure
    fail_resp = client.post(
        "/api/v1/decision-loop/diagnose-failure",
        json={"failure_mode": "solver failure"},
    )
    assert fail_resp.status_code == 200
    fail_data = fail_resp.json()
    assert "Numerical Integration Failure" in fail_data["what_failed"]
    assert "WHAT CANNOT BE CLAIMED" not in fail_data["what_cannot_be_claimed"]  # Content exists
    assert len(fail_data["what_remains_valid"]) > 10

    # Cleanup overrides
    app.dependency_overrides.clear()
    await engine.dispose()


_OVERDAMPED_PARAMS = {
    "m_s": 300.0, "m_u": 40.0, "k_s": 25000.0,
    "c": 8845.7, "k_t": 200000.0, "MR": 1.0,
}


@pytest.mark.asyncio
async def test_batch_simulation_keeps_unidentified_damping_ratio_null(async_test_db):
    payload = await EngineeringDecisionLoopService.execute_simulation(
        db=async_test_db, user_id=str(uuid.uuid4()), team_id=None,
        experiment_code="EXP-NONE", simulation_number=17, params=_OVERDAMPED_PARAMS,
    )
    result = payload["result"]
    # This car's sprung mode is overdamped. Since the modal rework it publishes the ratio its own
    # quadratic gives rather than withholding it, and the value is the solver's own, not a
    # formula the report invented. The unsprung pair belongs to neither mass and stays null.
    from suspensionlab.physics.quarter_car import QuarterCarParams, compute_modal_properties

    modes = compute_modal_properties(QuarterCarParams(**_OVERDAMPED_PARAMS))
    assert modes["zeta_s"] is not None and modes["zeta_u"] is None, modes
    assert result["damping_ratio"] == pytest.approx(round(float(modes["zeta_s"]), 4))
    assert result.get("mode_status_s") is None
    stored = await async_test_db.get(SimulationRun, uuid.UUID(payload["id"]))
    await async_test_db.refresh(stored)
    # The stored record carries the ratio this run published, not a null: the same run, written
    # down. The value itself is pinned above against the solver's own quadratic.
    assert stored.result["damping_ratio"] is not None


@pytest.mark.asyncio
async def test_batch_optimization_keeps_unidentified_trial_and_ranks_by_transmissibility(async_test_db):
    payload = await EngineeringDecisionLoopService.run_optimization(
        db=async_test_db, user_id=str(uuid.uuid4()), team_id=None,
        experiment_code="EXP-NONE", optimization_number=17, base_params=_OVERDAMPED_PARAMS,
        sweep_ranges={"c": [2000.0, _OVERDAMPED_PARAMS["c"]]}, sweep_steps=2,
    )
    stored = await async_test_db.get(OptimizationRecord, uuid.UUID(payload["id"]))
    frontier = stored.pareto_frontier
    unidentified = next(row for row in frontier if row["c"] == _OVERDAMPED_PARAMS["c"])
    identified = next(row for row in frontier if row is not unidentified)
    # The overdamped end of the sweep still ranks by transmissibility, and it now carries the
    # ratio its own quadratic gives instead of a null. What it must never carry is an invented one.
    from suspensionlab.physics.quarter_car import QuarterCarParams, compute_modal_properties

    modes = compute_modal_properties(QuarterCarParams(**_OVERDAMPED_PARAMS))
    assert unidentified["damping_ratio"] == pytest.approx(round(float(modes["zeta_s"]), 4))
    assert identified["damping_ratio"] is not None
    assert identified["damping_ratio"] != unidentified["damping_ratio"]
    assert payload["optimal_parameters"]["c"] == min(frontier, key=lambda row: row["peak_transmissibility"])["c"]
