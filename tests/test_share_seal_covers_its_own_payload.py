"""A share's params_hash must be the hash of its params, and the reader must not cry tamper without evidence.

The public reader recomputes canonical_hash(report.params) and compares it to report.params_hash.
The writer stored hydrated["input_hash"] in that column, and the input hash is taken over the
profile/road payload, not over params, so the two could never agree: every report created through
create_or_get_persisted_report reported "TAMPER DETECTED / INVALID SIGNATURE" to whoever opened
the link. The first test below drives the real writer, which is the path that was broken; a test
that builds the row by hand cannot see it.

Rows written before this fix still carry the input hash in that column. Those rows cannot prove
their params, and the honest answer is "unproven", not "tampered": the row keeps the input hash
in its own column, so the shape is recognised exactly and nothing is re-hashed or rewritten.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from suspensionlab.backend.api.routes.share_routes import get_shared_report
from suspensionlab.backend.database.models.shared_report import SharedReport
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.backend.services import report_service

USER_ID = str(uuid.uuid4())
PROFILE = {"profile_type": "standard_step_75mm", "road": {"kind": "iso_8608", "class": "C"}}
PARAMS = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}
RESULT = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "ddz_s": [0.0, 0.2, 0.0, -0.2, 0.0],
    "rms_body_accel": 0.421,
}


def _run(label: str) -> SimulationRun:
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


def _db_serving(report: SharedReport):
    db = AsyncMock()
    holder = MagicMock()
    holder.scalar_one_or_none.return_value = report
    db.execute = AsyncMock(return_value=holder)
    return db


def _row(**overrides) -> SharedReport:
    fields = dict(
        token=str(uuid.uuid4()),
        simulation_type="quarter_car",
        params=dict(PARAMS),
        result=dict(RESULT),
        title="Test Report",
        notes="",
        params_hash=canonical_hash(PARAMS),
        result_hash=canonical_hash(RESULT),
        input_hash=canonical_hash(PROFILE),
        provenance="verified",
        is_public=True,
        created_at=datetime.now(timezone.utc),
    )
    fields.update(overrides)
    return SharedReport(**fields)


@pytest.mark.asyncio
async def test_the_writer_stores_a_hash_of_the_params_it_stored():
    report = await report_service.create_or_get_persisted_report(
        _db_returning(_run("RUN-000201")), "RUN-000201", USER_ID, "engineer@team.example", "LEAD_ENGINEER"
    )

    assert report.params == PARAMS
    assert report.params_hash == canonical_hash(report.params)
    # The input hash is a hash of the profile, not of the params, and it stays in its own column.
    assert report.params_hash != report.input_hash


@pytest.mark.asyncio
async def test_a_report_created_through_the_writer_is_not_reported_as_tampered():
    report = await report_service.create_or_get_persisted_report(
        _db_returning(_run("RUN-000202")), "RUN-000202", USER_ID, "engineer@team.example", "LEAD_ENGINEER"
    )
    # Column defaults (created_at, is_public) are filled by the flush, and the writer's fake
    # session never flushes, so the row is completed the way the database would have it.
    report.is_public = True
    report.created_at = datetime.now(timezone.utc)

    resp = await get_shared_report(token=report.token, db=_db_serving(report))

    assert resp.provenance.tamper_detected is False
    assert resp.provenance.payload_verified is True


@pytest.mark.asyncio
async def test_a_share_with_no_artifact_hash_keeps_its_payload_signature():
    # Two seals, two claims: no artifact hash means the file is unsealed, and it says nothing
    # about whether the params and result are the ones that were recorded. That claim survives.
    run = _run("RUN-000203")
    # References present, so the row is stamped verified and only the artifact hash is missing.
    run.vehicle_ref = "CAR-07"
    run.setup_ref = "REV-28.4"
    run.track_ref = "SPA-FRANCORCHAMPS"
    run.tire_ref = "TIRE-MF52-COMPOUND-SOFT"
    run.telemetry_ref = "TELEMETRY-SYNC-Q2"
    report = await report_service.create_or_get_persisted_report(
        _db_returning(run), "RUN-000203", USER_ID, "engineer@team.example", "LEAD_ENGINEER"
    )
    assert report.provenance == "verified"
    report.is_public = True
    report.created_at = datetime.now(timezone.utc)
    report.artifact_hash = None

    resp = await get_shared_report(token=report.token, db=_db_serving(report))

    assert resp.provenance.status == "unverified_no_artifact"
    assert resp.provenance.signature_valid is True
    assert resp.provenance.tamper_detected is False


@pytest.mark.asyncio
async def test_a_legacy_row_is_unproven_rather_than_tampered():
    # Written before the fix: the params_hash column holds the input hash.
    legacy = _row(params_hash=canonical_hash(PROFILE), input_hash=canonical_hash(PROFILE))

    resp = await get_shared_report(token=legacy.token, db=_db_serving(legacy))

    assert resp.provenance.tamper_detected is False
    assert resp.provenance.status == "unverified_legacy_params"


async def _verifying_report(label: str):
    run = _run(label)
    run.vehicle_ref = "CAR-07"
    run.setup_ref = "REV-28.4"
    run.track_ref = "SPA-FRANCORCHAMPS"
    run.tire_ref = "TIRE-MF52-COMPOUND-SOFT"
    run.telemetry_ref = "TELEMETRY-SYNC-Q2"
    report = await report_service.create_or_get_persisted_report(
        _db_returning(run), label, USER_ID, "engineer@team.example", "LEAD_ENGINEER"
    )
    report.is_public = True
    report.created_at = datetime.now(timezone.utc)
    return report


@pytest.mark.asyncio
async def test_altering_one_stored_result_value_after_a_verifying_write_is_tampering():
    """The negative case, in the shape the audit names: a report that verifies, one value moved.

    If the reader were ever widened to answer "unproven" to every mismatch, this is the test
    that fails: the row carries a real hash over the payload it was written with, so the
    disagreement is evidence, not an absence of one.
    """
    report = await _verifying_report("RUN-000221")
    before = await get_shared_report(token=report.token, db=_db_serving(report))
    assert before.provenance.tamper_detected is False, "the report did not verify to begin with"

    # One stored value moved, the way an edit to the row would move it.
    report.result["rms_body_accel"] = 0.200

    resp = await get_shared_report(token=report.token, db=_db_serving(report))

    assert resp.provenance.tamper_detected is True
    assert resp.provenance.payload_verified is False
    # The signature itself was never evaluated: it is taken over the stored hashes, and this
    # payload no longer matches them, so there is nothing to check it against. None says that;
    # False would claim a signature had been examined and failed.
    assert resp.provenance.signature_valid is None
    # Still the label the row carries, so the page reports tampering rather than an absence.
    assert resp.provenance.status == "verified"
    assert resp.provenance.status != "unverified_legacy_params"


@pytest.mark.asyncio
async def test_altering_one_stored_param_after_a_verifying_write_is_tampering():
    report = await _verifying_report("RUN-000222")
    before = await get_shared_report(token=report.token, db=_db_serving(report))
    assert before.provenance.tamper_detected is False, "the report did not verify to begin with"

    report.params["k_s"] = 41000.0

    resp = await get_shared_report(token=report.token, db=_db_serving(report))

    assert resp.provenance.tamper_detected is True
    assert resp.provenance.status == "verified"
    assert resp.provenance.status != "unverified_legacy_params"


@pytest.mark.asyncio
async def test_params_changed_after_the_seal_was_taken_are_still_tampering():
    # A real hash over the original params, then the params moved.
    original = dict(PARAMS)
    moved = dict(PARAMS, k_s=41000.0)
    row = _row(
        params=moved,
        params_hash=canonical_hash(original),
        input_hash=canonical_hash(PROFILE),
    )

    resp = await get_shared_report(token=row.token, db=_db_serving(row))

    assert resp.provenance.tamper_detected is True
    assert resp.provenance.payload_verified is False
