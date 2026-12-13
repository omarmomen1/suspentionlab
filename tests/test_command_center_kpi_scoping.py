"""
tests/test_command_center_kpi_scoping.py
=========================================
The command center's KPI row and the decisions panel may only show numbers that belong to the
vehicle the page says is selected.

The endpoint filtered the runs query by vehicle_id and setup_id, but the proposals query filtered
by user and team alone, and the decision query took the newest decision whatever vehicle it was
made for. So a proposal for one car supplied the Lap Time Delta under a header naming another, or
none at all.

The selection arrives from the frontend as the literal string "No vehicle selected" when the
workspace has nothing loaded, so the empty case is a value that must match nothing rather than
everything.

These tests run on SQLite: what is under test is the shape of the two queries and the match against
the selection, and neither depends on which engine answers.
"""

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from suspensionlab.backend.api.routes.question_routes import get_command_center_kpis
from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.engineering_decision import EngineeringDecision
from suspensionlab.backend.database.models.setup_proposal import SetupProposal
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.database.models.vehicle_twin import VehicleTwin


def _lap_effect(delta: float) -> list:
    return [
        {
            "metric": "lap_time",
            "unit": "s",
            "baseline": 90.0,
            "predicted": 90.0 + delta,
            "change_pct": round(delta / 90.0 * 100, 3),
            "improved": delta < 0,
        }
    ]


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [
        VehicleTwin.__table__,
        SetupProposal.__table__,
        EngineeringDecision.__table__,
        SimulationRun.__table__,
    ]
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=tables))
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def user():
    return SimpleNamespace(user_id=uuid.uuid4(), team_id=None, is_admin=False)


async def _seed(db, user, car_ref: str, setup_ref: str, decision_id: str, delta: float, confidence: float):
    twin = VehicleTwin(
        id=uuid.uuid4(),
        car_ref=car_ref,
        setup_ref=setup_ref,
        track_ref="Michigan Autocross",
        user_id=user.user_id,
        team_id=None,
        base_params={"k_s": 38000.0},
        calibrated_params=None,
        calibration_count=0,
        last_identification=None,
    )
    db.add(twin)
    await db.flush()

    db.add(
        SetupProposal(
            id=uuid.uuid4(),
            twin_id=twin.id,
            user_id=user.user_id,
            team_id=None,
            problem=f"Entry oversteer on {car_ref}",
            focus="handling",
            baseline_params={"k_s": 38000.0},
            tested_setups=12,
            feasible_found=3,
            recommended_params={"k_s": 40000.0},
            param_changes=[{"parameter": "k_s", "current": 38000.0, "recommended": 40000.0, "change_pct": 5.3}],
            predicted_effects=_lap_effect(delta),
            constraint_violations=[],
            confidence=confidence,
            status="PROPOSED",
        )
    )

    db.add(
        EngineeringDecision(
            id=uuid.uuid4(),
            decision_id=decision_id,
            question=f"Which setup for {car_ref}?",
            context={"vehicle": car_ref, "setup": setup_ref, "track": "Michigan Autocross"},
            candidates=[],
            selected_option={"k_s": 40000.0},
            reason="Less entry oversteer.",
            tradeoffs=[],
            risks=[],
            simulation_evidence={},
            telemetry_evidence={},
            validation_evidence={},
            status="RECOMMENDED",
            author="Engineer",
            artifact_hashes={},
            user_id=user.user_id,
            team_id=None,
        )
    )
    await db.flush()


@pytest.mark.asyncio
async def test_a_selected_vehicle_shows_only_its_own_proposal_and_decision(db, user):
    await _seed(db, user, "CAR-A", "SETUP-A", "DEC-A", -0.214, 0.71)
    await _seed(db, user, "CAR-B", "SETUP-B", "DEC-B", -0.500, 0.63)

    result = await get_command_center_kpis(vehicle_id="CAR-A", setup_id="SETUP-A", user=user, db=db)

    lap = result["kpis"][0]
    assert lap["value"] == "-0.214", "the lap delta must come from CAR-A's proposal, not CAR-B's"
    assert result["active_decision"]["decision_id"] == "DEC-A"


@pytest.mark.asyncio
async def test_the_other_vehicles_proposal_and_decision_are_absent(db, user):
    await _seed(db, user, "CAR-A", "SETUP-A", "DEC-A", -0.214, 0.71)
    await _seed(db, user, "CAR-B", "SETUP-B", "DEC-B", -0.500, 0.63)

    result = await get_command_center_kpis(vehicle_id="CAR-B", setup_id="SETUP-B", user=user, db=db)

    assert result["kpis"][0]["value"] == "-0.500"
    assert result["active_decision"]["decision_id"] == "DEC-B"


@pytest.mark.asyncio
async def test_nothing_selected_shows_neither_proposal_nor_decision(db, user):
    await _seed(db, user, "CAR-A", "SETUP-A", "DEC-A", -0.214, 0.71)

    # The frontend sends these two strings when the workspace has nothing loaded.
    result = await get_command_center_kpis(
        vehicle_id="No vehicle selected", setup_id="No setup selected", user=user, db=db
    )

    lap = result["kpis"][0]
    assert lap["value"] is None, "a stored proposal for another car must not supply the lap delta"
    assert lap["empty_reason"] == "AWAITING SIMULATION"
    assert result["active_decision"] is None, "a decision for another car must not render"


@pytest.mark.asyncio
async def test_the_lap_row_claims_no_solver_backend_or_confidence_it_was_not_given(db, user):
    await _seed(db, user, "CAR-A", "SETUP-A", "DEC-A", -0.214, 0.0)

    result = await get_command_center_kpis(vehicle_id="CAR-A", setup_id="SETUP-A", user=user, db=db)
    provenance = result["kpis"][0]["provenance"]

    assert provenance["solver"] is None
    assert provenance["backend"] is None
    assert provenance["modelVersion"] is None
    # 0.0 is the column default, not a computed confidence.
    assert provenance["confidence"] is None
