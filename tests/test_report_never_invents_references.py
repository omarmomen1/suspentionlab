"""A report must never invent a reference, and must not be stamped verified without one.

The artifact a buyer keeps and forwards is the PDF. If a run carries no tire, telemetry,
vehicle, setup or track reference, the report used to fill the gap with identifiers the run
never had ("TIRE-MF52-COMPOUND-SOFT", "REV-01", "TELEMETRY-SYNC-RUN-000183", ...) and sign
them into the artifact hash under provenance "verified". These tests pin the honest behaviour:
the absence is carried through, and the report says so.
"""
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.backend.services import report_service

USER_ID = str(uuid.uuid4())
PROFILE = {"profile_type": "standard_step_75mm"}
PARAMS = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}
RESULT = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "ddz_s": [0.0, 0.2, 0.0, -0.2, 0.0],
    "rms_body_accel": 0.421,
}


def _run(label: str, **refs) -> SimulationRun:
    return SimulationRun(
        id=uuid.uuid4(),
        label=label,
        seq=int(label.split("-")[1]),
        user_id=uuid.UUID(USER_ID),
        params=dict(PARAMS),
        result=dict(RESULT),
        profile=dict(PROFILE),
        params_hash=canonical_hash(PARAMS),
        result_hash=canonical_hash(RESULT),
        input_hash=canonical_hash(PROFILE),
        physics_version="quarter-car-v2",
        solver_version="rk4-bdf-1.0",
        model_validity={"status": "UNVALIDATED"},
        created_at=datetime.now(timezone.utc),
        **refs,
    )


def _db_returning(*results):
    db = AsyncMock()
    responses = []
    for value in results:
        holder = MagicMock()
        holder.scalar_one_or_none.return_value = value
        responses.append(holder)
    while len(responses) < 6:
        holder = MagicMock()
        holder.scalar_one_or_none.return_value = None
        responses.append(holder)
    db.execute = AsyncMock(side_effect=responses)
    return db


@pytest.mark.asyncio
async def test_a_run_without_references_reports_its_absences_instead_of_inventing_them():
    run = _run("RUN-000183")
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000183")

    assert hydrated["vehicle_ref"] is None
    assert hydrated["setup_ref"] is None
    assert hydrated["tire_ref"] is None
    assert hydrated["track_ref"] is None
    assert hydrated["telemetry_ref"] is None
    assert hydrated["missing_references"] == [
        "setup_ref",
        "telemetry_ref",
        "tire_ref",
        "track_ref",
        "vehicle_ref",
    ]

    # Nothing invented reaches the report body or the artifact.
    body = json.dumps(
        {k: v for k, v in hydrated.items() if k != "params"},
        default=str,
    )
    for invented in ("TIRE-MF52-COMPOUND-SOFT", "TELEMETRY-SYNC-", "REV-01", "VEHICLE-0"):
        assert invented not in body, f"the report still invents {invented}"

    # The absence is what the artifact hash is taken over, so it is visible in the seal.
    assert hydrated["artifact_hash"] == report_service.build_canonical_artifact_hash(
        run_id="RUN-000183",
        vehicle_ref=report_service.ABSENT_REFERENCE,
        setup_ref=report_service.ABSENT_REFERENCE,
        tire_ref=report_service.ABSENT_REFERENCE,
        track_ref=report_service.ABSENT_REFERENCE,
        physics_version="quarter-car-v2",
        solver_version="rk4-bdf-1.0",
        software_build=hydrated["software_build"],
        input_hash=canonical_hash(PROFILE),
        result_hash=canonical_hash(RESULT),
        metrics=hydrated["metrics"],
        validation_status=hydrated["validation_status"],
    )


@pytest.mark.asyncio
async def test_a_run_with_references_reports_them_unchanged():
    run = _run(
        "RUN-000184",
        vehicle_ref="CAR-07",
        setup_ref="REV-28.4",
        track_ref="SPA-FRANCORCHAMPS",
        tire_ref="TIRE-MF52-COMPOUND-SOFT",
        telemetry_ref="TELEMETRY-SYNC-Q2",
    )
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000184")

    assert hydrated["missing_references"] == []
    assert hydrated["vehicle_ref"] == "CAR-07"
    assert hydrated["setup_ref"] == "REV-28.4"
    assert hydrated["track_ref"] == "SPA-FRANCORCHAMPS"
    assert hydrated["tire_ref"] == "TIRE-MF52-COMPOUND-SOFT"
    assert hydrated["telemetry_ref"] == "TELEMETRY-SYNC-Q2"


@pytest.mark.asyncio
async def test_a_report_with_a_missing_reference_is_not_stamped_verified():
    run = _run("RUN-000185", vehicle_ref="CAR-07")
    report = await report_service.create_or_get_persisted_report(
        _db_returning(run, None), "RUN-000185", USER_ID, "engineer@team.example", "LEAD_ENGINEER"
    )
    # Not verified, because a reference the run does not carry cannot be signed into it. Not
    # client-asserted either: this report was built from a run the server executed, and telling
    # the reader otherwise said the engine had not produced numbers the engine produced.
    assert report.provenance == "server_executed_missing_references"
    assert report.provenance != "client-asserted"
    assert report.tire_ref is None


@pytest.mark.asyncio
async def test_a_report_with_every_reference_is_stamped_verified():
    run = _run(
        "RUN-000186",
        vehicle_ref="CAR-07",
        setup_ref="REV-28.4",
        track_ref="SPA-FRANCORCHAMPS",
        tire_ref="TIRE-MF52-COMPOUND-SOFT",
        telemetry_ref="TELEMETRY-SYNC-Q2",
    )
    report = await report_service.create_or_get_persisted_report(
        _db_returning(run, None), "RUN-000186", USER_ID, "engineer@team.example", "LEAD_ENGINEER"
    )
    assert report.provenance == "verified"
    assert report.tire_ref == "TIRE-MF52-COMPOUND-SOFT"
