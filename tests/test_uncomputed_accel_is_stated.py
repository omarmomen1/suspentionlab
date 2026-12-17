"""A body-acceleration figure the run did not compute must be stated, not dropped.

hydrate_engineering_report read rms_body_accel as float(result.get("rms_body_accel") or 0.0)
and then only added the metric row when the value was above zero. A run with no acceleration
in its result therefore lost the row entirely: the report showed one row fewer than it had
facts for, and nothing marked the gap. The absence is now carried as None and the row says
the number was not computed, which is what the VDV and modal-property rows already do.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from suspensionlab.backend.api.routes.share_routes import get_shared_report
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.backend.services import report_service

USER_ID = str(uuid.uuid4())
PROFILE = {"profile_type": "standard_step_75mm"}
PARAMS = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}
RESULT_WITHOUT_ACCEL = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
}
RESULT_WITH_ACCEL = dict(RESULT_WITHOUT_ACCEL, rms_body_accel=0.421)


def _run(label: str, result: dict) -> SimulationRun:
    return SimulationRun(
        id=uuid.uuid4(),
        label=label,
        seq=int(label.split("-")[1]),
        user_id=uuid.UUID(USER_ID),
        params=dict(PARAMS),
        result=dict(result),
        profile=dict(PROFILE),
        params_hash=canonical_hash(PARAMS),
        result_hash=canonical_hash(result),
        input_hash=canonical_hash(PROFILE),
        physics_version="quarter-car-v2",
        solver_version="rk4-bdf-1.0",
        model_validity={"status": "UNVALIDATED"},
        created_at=datetime.now(timezone.utc),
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


def _db_serving(report):
    db = AsyncMock()
    holder = MagicMock()
    holder.scalar_one_or_none.return_value = report
    db.execute = AsyncMock(return_value=holder)
    return db


@pytest.mark.asyncio
async def test_a_run_without_acceleration_reports_the_gap_instead_of_dropping_the_row():
    hydrated = await report_service.hydrate_engineering_report(
        _db_returning(_run("RUN-000231", RESULT_WITHOUT_ACCEL)), "RUN-000231"
    )

    assert hydrated["result"]["rms_body_accel"] is None
    assert hydrated["metrics"]["Unweighted RMS Accel"] == report_service.ACCEL_NOT_COMPUTED
    assert "0.0000" not in hydrated["metrics"]["Unweighted RMS Accel"]


@pytest.mark.asyncio
async def test_a_run_that_reported_acceleration_still_shows_its_number():
    hydrated = await report_service.hydrate_engineering_report(
        _db_returning(_run("RUN-000232", RESULT_WITH_ACCEL)), "RUN-000232"
    )

    assert hydrated["result"]["rms_body_accel"] == pytest.approx(RESULT_WITH_ACCEL["rms_body_accel"])
    assert hydrated["metrics"]["Unweighted RMS Accel"] == f"{RESULT_WITH_ACCEL['rms_body_accel']:.4f} m/s²"


@pytest.mark.asyncio
async def test_the_published_payload_carries_the_absence():
    report = await report_service.create_or_get_persisted_report(
        _db_returning(_run("RUN-000233", RESULT_WITHOUT_ACCEL)),
        "RUN-000233",
        USER_ID,
        "engineer@team.example",
        "LEAD_ENGINEER",
    )
    report.is_public = True
    report.created_at = datetime.now(timezone.utc)

    assert report.result["rms_body_accel"] is None
    assert report.metrics["Unweighted RMS Accel"] == report_service.ACCEL_NOT_COMPUTED

    resp = await get_shared_report(token=report.token, db=_db_serving(report))
    assert resp.result["rms_body_accel"] is None
    assert resp.metrics["Unweighted RMS Accel"] == report_service.ACCEL_NOT_COMPUTED
