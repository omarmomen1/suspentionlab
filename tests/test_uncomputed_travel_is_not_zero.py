"""A run that did not report suspension travel must not be published as 0.00 mm.

hydrate_engineering_report read both travel figures as float(result.get(key) or 0.0), so an
absence became a measured zero and the public report page, which prints any number it is handed,
showed "Susp Travel 0.00 mm" and "Peak Travel 0.00 mm" for a run that never computed travel. The
page prints a dash for anything that is not a number, so the honest value is None.

These tests go through the writer as well, because the payload the reader hashes is the payload
the writer stored, so the absence has to survive that path unchanged. Whether the seal over that
payload verifies is covered separately by tests/test_share_seal_covers_its_own_payload.py.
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
RESULT_WITHOUT_TRAVEL = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "ddz_s": [0.0, 0.2, 0.0, -0.2, 0.0],
    "rms_body_accel": 0.421,
}
RESULT_WITH_TRAVEL = dict(RESULT_WITHOUT_TRAVEL, rms_susp_travel=0.0184, peak_susp_travel=0.0521)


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
async def test_a_run_without_travel_reports_no_travel_figure():
    hydrated = await report_service.hydrate_engineering_report(
        _db_returning(_run("RUN-000211", RESULT_WITHOUT_TRAVEL)), "RUN-000211"
    )

    assert hydrated["result"]["rms_susp_travel"] is None
    assert hydrated["result"]["peak_susp_travel"] is None


@pytest.mark.asyncio
async def test_a_run_that_reported_travel_keeps_its_numbers():
    hydrated = await report_service.hydrate_engineering_report(
        _db_returning(_run("RUN-000212", RESULT_WITH_TRAVEL)), "RUN-000212"
    )

    # The numbers the run reported are the numbers the report carries, unchanged.
    assert hydrated["result"]["rms_susp_travel"] == pytest.approx(RESULT_WITH_TRAVEL["rms_susp_travel"])
    assert hydrated["result"]["peak_susp_travel"] == pytest.approx(RESULT_WITH_TRAVEL["peak_susp_travel"])


@pytest.mark.asyncio
async def test_the_published_payload_carries_the_absence_and_still_verifies():
    report = await report_service.create_or_get_persisted_report(
        _db_returning(_run("RUN-000213", RESULT_WITHOUT_TRAVEL)),
        "RUN-000213",
        USER_ID,
        "engineer@team.example",
        "LEAD_ENGINEER",
    )
    report.is_public = True
    report.created_at = datetime.now(timezone.utc)

    # What the public page reads: not a number, so it prints a dash rather than "0.00 mm".
    assert report.result["rms_susp_travel"] is None
    assert report.result["peak_susp_travel"] is None

    # And nothing re-defaults it on the way out to the reader.
    resp = await get_shared_report(token=report.token, db=_db_serving(report))
    assert resp.result["rms_susp_travel"] is None
    assert resp.result["peak_susp_travel"] is None
