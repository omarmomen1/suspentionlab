"""A run the server executed does not read as client-supplied because a reference is missing.

The demo link a new trial opens is a report over a run this server executed at signup. That run
carries no tyre reference and no telemetry reference, so `missing_references` is non-empty, and
the report row was written with provenance "client-asserted" for exactly that reason. The
recipient page then told the person holding the link that the contents "were supplied by the
client that shared them, not produced by the engine" - about numbers the engine had produced.

Missing reference metadata and missing server execution are different facts. These tests hold
both directions: a server-executed run with a thin reference set must not read as client-supplied,
and a share whose contents really came from the client must still read that way.
"""
from __future__ import annotations

import uuid

import pytest

USER_ID = "00000000-0000-0000-0000-000000000000"


async def _make_run(db, *, tire_ref, telemetry_ref, seq):
    from suspensionlab.backend.database.models.simulation_run import SimulationRun
    from suspensionlab.backend.security.audit import canonical_hash

    params = {"spring_rate": 35000.0}
    result = {"rms_body_accel": 4.5738}
    run = SimulationRun(
        seq=seq,
        label=f"RUN-T{uuid.uuid4().hex[:6].upper()}",
        user_id=uuid.UUID(USER_ID),
        simulation_type="quarter_car",
        title="Trial seeded corner entry",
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


async def test_a_server_executed_run_with_a_missing_tire_reference_is_not_client_supplied(db_session):
    """The demo case: the engine ran it, the run has no tyre or telemetry reference."""
    from suspensionlab.backend.services import report_service

    run = await _make_run(db_session, tire_ref=None, telemetry_ref=None, seq=900001)

    report = await report_service.create_or_get_persisted_report(
        db_session, str(run.id), USER_ID, "test@suspensionlab.pro", "engineer", None
    )

    assert report.provenance == "server_executed_missing_references", (
        "a run this server executed is still labelled as if the client supplied its contents"
    )
    assert report.provenance != "client-asserted"


async def test_the_same_run_with_its_references_present_is_verified(db_session):
    """The other side of the same line: nothing missing, nothing downgraded."""
    from suspensionlab.backend.services import report_service

    run = await _make_run(
        db_session, tire_ref="TIR-2026-01", telemetry_ref="TEL-2026-14", seq=900002
    )

    report = await report_service.create_or_get_persisted_report(
        db_session, str(run.id), USER_ID, "test@suspensionlab.pro", "engineer", None
    )

    assert report.provenance == "verified"


async def test_the_recipient_of_that_link_is_told_the_server_ran_it(db_session, client):
    """What the person holding the demo link reads, through the public read path."""
    from suspensionlab.backend.services import report_service

    run = await _make_run(db_session, tire_ref=None, telemetry_ref=None, seq=900003)
    report = await report_service.create_or_get_persisted_report(
        db_session, str(run.id), USER_ID, "test@suspensionlab.pro", "engineer", None
    )
    report.is_public = True
    await db_session.commit()

    res = await client.get(f"/api/v1/reports/{report.token}")

    assert res.status_code == 200
    status = res.json()["provenance"]["status"]
    assert status == "server_executed_missing_references"
    assert status != "client-asserted"


async def test_a_share_the_client_supplied_still_reads_as_client_asserted(
    authenticated_client, monkeypatch
):
    """The case the client-asserted label exists for, held against the same route."""

    async def _audit_recorded(**_kwargs):
        return None

    # The audit write is not what this test is about; the route refuses to issue a token without
    # one, so it is stubbed rather than left to the local harness's audit backend.
    monkeypatch.setattr(
        "suspensionlab.backend.security.audit.require_audit_event", _audit_recorded
    )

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
    assert res.json()["provenance"] == "client-asserted"


def test_a_server_executed_claim_without_an_artifact_hash_still_reports_unsealed():
    """The seal rule is unchanged: no artifact hash means no seal, whatever the label claims."""
    from suspensionlab.backend.core.share_provenance import reported_share_provenance

    assert (
        reported_share_provenance("server_executed_missing_references", None)
        == "unverified_no_artifact"
    )
    assert (
        reported_share_provenance("server_executed_missing_references", "abc123")
        == "server_executed_missing_references"
    )
    assert reported_share_provenance("client-asserted", None) == "client-asserted"
