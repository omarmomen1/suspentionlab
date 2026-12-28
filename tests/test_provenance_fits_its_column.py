"""Every provenance state the writers store fits the column that stores it.

#683 started writing "server_executed_missing_references" (34 characters) into
shared_reports.provenance, declared String(20). Postgres rejects that INSERT with "value too long
for type character varying(20)", so create_from_run answered 500 in production, no report row was
written, and a fresh trial could not create a share link at all. The suite did not notice because
it runs on SQLite, which ignores column lengths - the same blindness that let the software_version
column overflow in this table before (migration f7a8b9c0d1e2).

These tests do not restate the values. They drive the real writers, then hold what those writers
actually stored against the column's declared length, read from the model.
"""
from __future__ import annotations

import uuid

import pytest

USER_ID = "00000000-0000-0000-0000-000000000000"


def _provenance_limit() -> int:
    from suspensionlab.backend.database.models.shared_report import SharedReport

    column = SharedReport.__table__.c.provenance
    length = getattr(column.type, "length", None)
    assert isinstance(length, int) and length > 0, (
        "shared_reports.provenance has no declared length; this test can no longer judge a value"
    )
    return length


async def _run(db, *, tire_ref, telemetry_ref, seq):
    from suspensionlab.backend.database.models.simulation_run import SimulationRun
    from suspensionlab.backend.security.audit import canonical_hash

    params = {"spring_rate": 35000.0}
    result = {"rms_body_accel": 4.5738}
    run = SimulationRun(
        seq=seq,
        label=f"RUN-P{uuid.uuid4().hex[:6].upper()}",
        user_id=uuid.UUID(USER_ID),
        simulation_type="quarter_car",
        title="Provenance width check",
        vehicle_ref="SLP-FS-EV-01",
        setup_ref="Setup A - Baseline",
        tire_ref=tire_ref,
        track_ref="FS-Michigan-Autocross",
        telemetry_ref=telemetry_ref,
        params=params,
        result=result,
        warnings=[],
        physics_version="quarter-car-v2",
        solver_version="scipy-1.17.1",
        software_version="test-build",
        params_hash=canonical_hash(params),
        result_hash=canonical_hash(result),
        input_hash=canonical_hash({"profile": "test"}),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run


@pytest.mark.asyncio
async def test_a_server_executed_run_with_missing_references_fits_its_column(db_session):
    from suspensionlab.backend.services import report_service

    limit = _provenance_limit()
    run = await _run(db_session, tire_ref=None, telemetry_ref=None, seq=910001)

    report = await report_service.create_or_get_persisted_report(
        db_session, str(run.id), USER_ID, "test@suspensionlab.pro", "engineer", None
    )

    assert len(report.provenance) <= limit, (
        f"the writer stored {report.provenance!r} ({len(report.provenance)} characters) in a "
        f"column declared {limit}. Postgres rejects that and SQLite does not, so this breaks "
        "report persistence in production only."
    )
    # Round trip: what the writer stored is what a reader gets back, whole. A value that fits the
    # column but is cut on the way out would fail here.
    from sqlalchemy import select

    from suspensionlab.backend.database.models.shared_report import SharedReport

    report_id = report.id
    db_session.expire_all()
    row = (
        await db_session.execute(
            select(SharedReport).where(SharedReport.id == report_id)
        )
    ).scalar_one()
    assert row.provenance == "server_executed_missing_references"


@pytest.mark.asyncio
async def test_a_verified_run_fits_its_column(db_session):
    from suspensionlab.backend.services import report_service

    limit = _provenance_limit()
    run = await _run(
        db_session, tire_ref="TIR-2026-01", telemetry_ref="TEL-2026-14", seq=910002
    )

    report = await report_service.create_or_get_persisted_report(
        db_session, str(run.id), USER_ID, "test@suspensionlab.pro", "engineer", None
    )

    assert len(report.provenance) <= limit, (
        f"the writer stored {report.provenance!r} ({len(report.provenance)} characters) in a "
        f"column declared {limit}"
    )
    from sqlalchemy import select

    from suspensionlab.backend.database.models.shared_report import SharedReport

    report_id = report.id
    db_session.expire_all()
    row = (
        await db_session.execute(
            select(SharedReport).where(SharedReport.id == report_id)
        )
    ).scalar_one()
    assert row.provenance == "verified"


@pytest.mark.asyncio
async def test_a_client_asserted_share_fits_its_column(authenticated_client, monkeypatch):
    """The other writer: POST /reports/share with params and result, no simulation id."""
    from suspensionlab.backend.database.models.shared_report import SharedReport
    from sqlalchemy import select

    async def _audit_recorded(**_kwargs):
        return None

    monkeypatch.setattr(
        "suspensionlab.backend.security.audit.require_audit_event", _audit_recorded
    )

    limit = _provenance_limit()
    res = await authenticated_client.post(
        "/api/v1/reports/share",
        json={
            "simulation_type": "quarter_car",
            "params": {"spring_rate": 35000.0},
            "result": {"rms_body_accel": 4.5738},
            "title": "Client-supplied numbers",
            "notes": "",
        },
    )
    assert res.status_code == 200, res.text
    stored = res.json()["provenance"]
    assert len(stored) <= limit, (
        f"the share route stored {stored!r} ({len(stored)} characters) in a column declared {limit}"
    )
