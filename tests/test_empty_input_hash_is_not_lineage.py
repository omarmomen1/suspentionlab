"""A fingerprint taken over nothing is not a run's input lineage.

The report page prints "SHA-256 Input Lineage Fingerprint" and then a hash. For a trial's seeded
run the value printed was 44136fa3... - the SHA-256 of an empty object - on a page whose whole
argument is that every result carries a verifiable input hash. A hash of nothing is not evidence
about anything, and printing it under that label is worse than printing nothing.

The rule: an input hash over an empty object is reported as absent. Stored rows are recognised,
not rewritten, so no seal is recomputed and no legacy row is touched.
"""
from __future__ import annotations

import uuid

USER_ID = "00000000-0000-0000-0000-000000000000"


def test_the_empty_object_hash_is_recognised_as_no_lineage():
    from suspensionlab.backend.security.audit import canonical_hash
    from suspensionlab.backend.core.share_provenance import EMPTY_INPUT_HASH, reported_input_hash

    # The constant really is the hash of an empty object, not a literal someone typed.
    assert EMPTY_INPUT_HASH == canonical_hash({})
    assert reported_input_hash(EMPTY_INPUT_HASH) is None
    assert reported_input_hash(None) is None
    assert reported_input_hash("") is None


def test_a_real_input_hash_is_returned_unchanged():
    from suspensionlab.backend.security.audit import canonical_hash
    from suspensionlab.backend.core.share_provenance import reported_input_hash

    real = canonical_hash({"vehicle": "CAR-07", "dataset": "SPA-Q2"})
    assert reported_input_hash(real) == real


async def test_the_public_reader_is_not_shown_a_fingerprint_of_nothing(db_session, client):
    """The stored shape that was being served: input_hash = sha256({}) on a public share."""
    from suspensionlab.backend.database.models.shared_report import SharedReport
    from suspensionlab.backend.security.audit import canonical_hash

    report = SharedReport(
        token=str(uuid.uuid4()),
        simulation_type="quarter_car",
        params={},
        result={},
        owner_id=uuid.UUID(USER_ID),
        title="Trial seeded corner entry",
        notes="",
        is_public=True,
        status="PROPOSED",
        provenance="verified",
        params_hash=canonical_hash({}),
        result_hash=canonical_hash({}),
        input_hash=canonical_hash({}),
    )
    db_session.add(report)
    await db_session.commit()

    res = await client.get(f"/api/v1/reports/{report.token}")

    assert res.status_code == 200
    assert res.json()["provenance"]["input_hash"] is None, (
        "the page is still handed the hash of an empty object to print as input lineage"
    )


async def test_a_real_input_hash_still_reaches_the_reader(db_session, client):
    from suspensionlab.backend.database.models.shared_report import SharedReport
    from suspensionlab.backend.security.audit import canonical_hash

    real = canonical_hash({"vehicle": "CAR-07", "dataset": "SPA-Q2"})
    report = SharedReport(
        token=str(uuid.uuid4()),
        simulation_type="quarter_car",
        params={},
        result={},
        owner_id=uuid.UUID(USER_ID),
        title="Real lineage",
        notes="",
        is_public=True,
        status="PROPOSED",
        provenance="verified",
        params_hash=canonical_hash({}),
        result_hash=canonical_hash({}),
        input_hash=real,
    )
    db_session.add(report)
    await db_session.commit()

    res = await client.get(f"/api/v1/reports/{report.token}")

    assert res.status_code == 200
    assert res.json()["provenance"]["input_hash"] == real
