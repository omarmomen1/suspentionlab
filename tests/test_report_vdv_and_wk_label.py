"""The report labels the acceleration by the filter that was applied, and computes VDV or says it did not.

Two numbers in the report were not what their labels said:

* When the run carried no ``rms_body_accel_wk``, the unweighted RMS was placed under the key
  "Wk-Weighted RMS Accel" and graded with the ISO 2631-1 Annex C table. The report also
  emitted ``comfort_weighting: "UNWEIGHTED"``, which nothing read.
* When the VDV integral came back empty, the code replaced it with
  ``rms_body_accel_wk * 1.4 * duration**0.25`` and printed it in m/s^1.75. 1.4 is a fitted
  multiplier, not an integral. The sibling 0.88 multiplier for the Wk filter was removed for
  being the same thing (see the comment above the RMS in report_service); this one survived.

These tests pin: an unweighted run is labelled unweighted and is not graded, and a VDV that
was not computed says so.
"""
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
TIME = [0.0, 0.01, 0.02, 0.03, 0.04]
ACCEL = [0.0, 0.2, 0.0, -0.2, 0.0]
SERIES = {
    "time": TIME,
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "ddz_s": ACCEL,
}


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


@pytest.mark.asyncio
async def test_an_unweighted_run_is_not_labelled_wk_weighted_and_is_not_graded():
    run = _run("RUN-000201", dict(SERIES, rms_body_accel=0.421))
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000201")

    assert hydrated["comfort_weighting"] == "UNWEIGHTED"
    assert hydrated["result"]["rms_body_accel_wk"] is None, (
        "the unweighted RMS must not be carried in the Wk field"
    )
    assert "Wk-Weighted RMS Accel" not in hydrated["metrics"], (
        "an unweighted RMS is not a Wk-weighted RMS"
    )
    assert hydrated["metrics"]["Unweighted RMS Accel"] == "0.4210 m/s²"
    assert hydrated["comfort_category"].startswith("NOT ASSESSED"), (
        "the ISO 2631-1 band needs the Wk filter; without it there is no category"
    )


@pytest.mark.asyncio
async def test_a_run_with_no_time_history_reports_vdv_as_not_computed():
    run = _run("RUN-000202", {"rms_body_accel": 0.421, "rms_body_accel_wk": 0.5})
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000202")

    assert hydrated["result"]["vdv"] is None
    assert hydrated["metrics"]["Vibration Dose Value (VDV)"] == (
        "NOT COMPUTED (no acceleration time history)"
    )


@pytest.mark.asyncio
async def test_a_weighted_run_reports_the_integral_and_its_band():
    run = _run("RUN-000203", dict(SERIES, rms_body_accel=0.421, rms_body_accel_wk=0.5))
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000203")

    expected_vdv = report_service.calculate_vdv(ACCEL, TIME)
    assert expected_vdv > 0.0
    assert hydrated["result"]["vdv"] == pytest.approx(expected_vdv, rel=1e-6)
    assert hydrated["metrics"]["Vibration Dose Value (VDV)"] == f"{expected_vdv:.2f} m/s^1.75"
    assert hydrated["metrics"]["Wk-Weighted RMS Accel"] == "0.5000 m/s²"
    assert hydrated["comfort_category"] not in ("", "NO VALUE")
    assert not hydrated["comfort_category"].startswith("NOT ASSESSED")
