"""A share is told one sentence, and that sentence matches what the share actually is.

Two routes tell a caller about the share they just made: POST /reports/share (share_routes) and
POST /reports/{id}/share (report_routes). Each used to carry its own copy of the decision. The
report route's copy branched on "verified" and sent every other state to one sentence saying no
artifact hash was on record, so a customer sharing a run the server had executed and sealed, whose
only defect was a missing tyre reference, was told at the moment of sharing that the link proved
nothing. The public page they then opened printed the canonical artifact hash.

These tests hold both directions: a run the server executed with a missing reference must not be
described as client-supplied or unsealed, and a run a client genuinely supplied must still be
described as client-supplied. They also fail if a state is added to the vocabulary without its own
sentence, which is the omission that produced the wrong branch in the first place.
"""
from __future__ import annotations

import uuid

import pytest

USER_ID = "00000000-0000-0000-0000-000000000000"


# ── the map itself ────────────────────────────────────────────────────────────────────────────


def test_every_state_has_its_own_sentence():
    from suspensionlab.backend.core.share_provenance import (
        SHARE_MESSAGES,
        SHARE_PROVENANCE_STATES,
    )

    missing = set(SHARE_PROVENANCE_STATES) - set(SHARE_MESSAGES)
    assert not missing, (
        f"these share states have no sentence of their own: {sorted(missing)}. A state without a "
        "sentence is what let one route answer with a sentence about a different state."
    )
    extra = set(SHARE_MESSAGES) - set(SHARE_PROVENANCE_STATES)
    assert not extra, (
        f"these sentences belong to no declared state: {sorted(extra)}; the vocabulary and the map "
        "have drifted apart"
    )
    texts = list(SHARE_MESSAGES.values())
    assert len(set(texts)) == len(texts), (
        "two states share one sentence, so at least one of them is being described by a claim "
        "about the other"
    )


def test_a_sealed_share_is_never_told_no_hash_is_on_record():
    from suspensionlab.backend.core.share_provenance import (
        SERVER_EXECUTED_STATES,
        reported_share_provenance,
        share_message,
    )

    artifact_hash = "a" * 64
    for stored in SERVER_EXECUTED_STATES:
        reported = reported_share_provenance(stored, artifact_hash)
        message = share_message(reported)
        assert "no artifact hash is on record" not in message, (
            f"stored {stored!r} carries an artifact hash, and the caller is told there is none: "
            f"{message!r}"
        )


def test_a_run_the_server_executed_is_not_described_as_client_supplied():
    from suspensionlab.backend.core.share_provenance import (
        reported_share_provenance,
        share_message,
    )

    message = share_message(
        reported_share_provenance("server_executed_missing_references", "a" * 64)
    )
    assert "client-supplied" in message, (
        "the sentence must say the contents are not client-supplied, or it leaves the buyer "
        f"unable to tell the difference: {message!r}"
    )
    assert "not client-supplied" in message, message
    assert "client-asserted" not in message, (
        f"a server-executed run is described with the client-asserted label: {message!r}"
    )


def test_a_run_a_client_supplied_still_reads_as_client_supplied():
    from suspensionlab.backend.core.share_provenance import (
        reported_share_provenance,
        share_message,
    )

    message = share_message(reported_share_provenance("client-asserted", None))
    assert "client-asserted" in message, (
        f"the other direction broke: client-supplied content lost its label: {message!r}"
    )
    assert "NOT verified engine output" in message, message


def test_an_unrecognised_state_makes_no_claim():
    from suspensionlab.backend.core.share_provenance import (
        UNRECOGNISED_STATE_MESSAGE,
        share_message,
    )

    message = share_message("a_state_this_build_has_never_seen")
    assert message == UNRECOGNISED_STATE_MESSAGE
    for claim in ("no artifact hash is on record", "client-asserted", "hash-sealed"):
        assert claim not in message, (
            f"an unknown state produced a claim it cannot support ({claim!r}): {message!r}"
        )


def test_both_routes_read_the_same_map():
    from suspensionlab.backend.api.routes.share_routes import _share_message
    from suspensionlab.backend.core.share_provenance import (
        SHARE_PROVENANCE_STATES,
        share_message,
    )

    for state in SHARE_PROVENANCE_STATES:
        assert _share_message(state) == share_message(state), (
            f"the share route answers {state!r} with a different sentence from the map"
        )


# ── the routes, over HTTP ────────────────────────────────────────────────────────────────────


async def _persisted_report(db_session, *, tire_ref, telemetry_ref, seq):
    """A report written by the real service, from a run this server executed."""
    from suspensionlab.backend.security.audit import canonical_hash
    from suspensionlab.backend.services import report_service
    from suspensionlab.backend.database.models.simulation_run import SimulationRun

    params = {"spring_rate": 35000.0}
    result = {"rms_body_accel": 4.5738}
    run = SimulationRun(
        seq=seq,
        label=f"RUN-P{uuid.uuid4().hex[:6].upper()}",
        user_id=uuid.UUID(USER_ID),
        simulation_type="quarter_car",
        title="Share sentence check",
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
    db_session.add(run)
    await db_session.commit()
    await db_session.refresh(run)
    return await report_service.create_or_get_persisted_report(
        db_session, str(run.id), USER_ID, "test@suspensionlab.pro", "engineer", None
    )


@pytest.mark.asyncio
async def test_report_route_tells_a_sealed_run_what_it_is(db_session, authenticated_client):
    """The route that was wrong: it must not claim a sealed share has no artifact hash."""
    from suspensionlab.backend.core.share_provenance import (
        SHARE_MESSAGES,
        reported_share_provenance,
    )

    report = await _persisted_report(db_session, tire_ref=None, telemetry_ref=None, seq=920001)
    assert report.artifact_hash, "the fixture must produce a sealed share for this test to mean"

    res = await authenticated_client.post(f"/api/v1/reports/{report.token}/share")
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["provenance"] == reported_share_provenance(
        report.provenance, report.artifact_hash
    )
    assert body["provenance"] == "server_executed_missing_references"
    assert body["message"] == SHARE_MESSAGES["server_executed_missing_references"], (
        f"the route answered with {body['message']!r}"
    )
    assert "no artifact hash is on record" not in body["message"], (
        "a share carrying an artifact hash was told there is none on record"
    )
    assert "client-asserted" not in body["message"]


@pytest.mark.asyncio
async def test_report_route_tells_a_verified_run_what_it_is(db_session, authenticated_client):
    from suspensionlab.backend.core.share_provenance import SHARE_MESSAGES

    report = await _persisted_report(
        db_session, tire_ref="TIR-2026-01", telemetry_ref="TEL-2026-14", seq=920002
    )
    res = await authenticated_client.post(f"/api/v1/reports/{report.token}/share")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["provenance"] == "verified"
    assert body["message"] == SHARE_MESSAGES["verified"], body["message"]


@pytest.mark.asyncio
async def test_share_route_still_labels_client_supplied_content(authenticated_client, monkeypatch):
    """The other direction at the other route: client-supplied content keeps its label."""
    from suspensionlab.backend.core.share_provenance import SHARE_MESSAGES

    async def _audit_recorded(**_kwargs):
        return None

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
    body = res.json()
    assert body["provenance"] == "client-asserted"
    assert body["message"] == SHARE_MESSAGES["client-asserted"], body["message"]
