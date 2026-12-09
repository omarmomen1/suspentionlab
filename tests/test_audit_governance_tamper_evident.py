"""
tests/test_audit_governance_tamper_evident.py
=============================================
Authoritative Test Suite for Tamper-Evident Engineering Governance.

Strict adherence to NON-NEGOTIABLE ENGINEERING RULES:
  - No mocks for real cryptographic operations or verification
  - Exact formula: H_n = SHA256(H_{n-1} || Canonical(Event_n))
  - Detects event modification, deletion, out-of-order sequence, and concurrent forks
  - Tests transactional outbox guaranteed delivery and idempotency
  - Verifies all 11 engineering governance event categories
"""
import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select, asc, delete
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.audit import AuditLog, AuditOutbox
from suspensionlab.backend.security.audit import (
    serialize_canonical_event,
    build_canonical_audit_envelope,
    compute_audit_hash,
    record_audit_event,
    verify_audit_hash_chain,
    verify_audit_hash_chain_detailed,
    verify_audit_db_chain,
    verify_audit_db_chain_detailed,
    enqueue_audit_event,
    process_audit_outbox,
    normalize_timestamp,
)


@pytest_asyncio.fixture
async def test_db():
    """Isolated in-memory SQLite database with fresh schema for each test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


# ─────────────────────────────────────────────────────────────────────────────
# 1. CANONICAL EVENT SERIALIZATION (RFC 8785) & DETERMINISM
# ─────────────────────────────────────────────────────────────────────────────

def test_canonical_event_serialization_deterministic():
    """Verify key ordering, whitespace normalization, and deterministic hashing."""
    obj1 = {"b": 2, "a": 1, "z": [3, 2, 1], "c": {"nested_b": True, "nested_a": "alpha"}}
    obj2 = {"a": 1, "z": [3, 2, 1], "c": {"nested_a": "alpha", "nested_b": True}, "b": 2}

    ser1 = serialize_canonical_event(obj1)
    ser2 = serialize_canonical_event(obj2)

    assert ser1 == ser2, "Canonical serialization must be strictly independent of dictionary key insertion order"
    assert " " not in ser1.replace("alpha", ""), "Canonical serialization must omit superfluous whitespace"

    hash1 = hashlib.sha256(ser1.encode("utf-8")).hexdigest()
    hash2 = hashlib.sha256(ser2.encode("utf-8")).hexdigest()
    assert hash1 == hash2


def test_timestamp_normalization_consistency():
    """Verify UTC normalization across aware, naive, and ISO string formats."""
    aware = datetime(2026, 9, 3, 14, 30, 0, 123456, tzinfo=timezone.utc)
    naive = datetime(2026, 9, 3, 14, 30, 0, 123456)
    iso_str = "2026-09-03T14:30:00.123456Z"

    norm_aware = normalize_timestamp(aware)
    norm_naive = normalize_timestamp(naive)
    norm_iso = normalize_timestamp(iso_str)

    assert norm_aware == norm_naive == norm_iso == "2026-09-03T14:30:00.123456Z"


# ─────────────────────────────────────────────────────────────────────────────
# 2. HASH CHAIN CRYPTOGRAPHY & MONOTONICITY
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_audit_hash_chain_formula_and_monotonic_sequence(test_db: AsyncSession):
    """Verify H_n = SHA256(H_{n-1} || Canonical(Event_n)) and sequence numbers."""
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())

    # Insert 5 events sequentially
    events = [
        ("VEHICLE_CREATED", {"name": "Formula Student 2026"}),
        ("SETUP_CHANGED", {"k_s": 42000.0, "c": 3200.0}),
        ("SIMULATION_RUN_CREATED", {"run_id": "RUN-000101"}),
        ("OPTIMIZATION_SUBMITTED", {"objective": "MINIMIZE_RMS_ACCEL"}),
        ("REPORT_APPROVAL_SIGN_OFF", {"decision": "APPROVED", "signer": "Chief Engineer"}),
    ]

    for ev_type, meta in events:
        await record_audit_event(
            db=test_db,
            event_type=ev_type,
            user_id=user_id,
            team_id=team_id,
            ip="10.0.0.1",
            metadata=meta,
        )

    # Read back rows ordered by sequence
    rows = (await test_db.execute(select(AuditLog).order_by(asc(AuditLog.sequence_number)))).scalars().all()
    assert len(rows) == 5

    # Verify monotonic sequence numbers
    for i, row in enumerate(rows, start=1):
        assert row.sequence_number == i

    # Genesis check
    assert rows[0].previous_hash == "GENESIS"

    # Manually recompute each block using SHA256(H_{n-1} || Canonical(Event_n))
    for i in range(len(rows)):
        prev_h = rows[i - 1].hash if i > 0 else "GENESIS"
        assert rows[i].previous_hash == prev_h

        env = build_canonical_audit_envelope(
            event_type=rows[i].event,
            user_id=str(rows[i].user_id) if rows[i].user_id else None,
            team_id=str(rows[i].team_id) if rows[i].team_id else None,
            ip=rows[i].ip,
            artifact_id=rows[i].artifact_id,
            sequence_number=rows[i].sequence_number,
            timestamp=rows[i].timestamp,
            event_data=rows[i].event_data,
        )
        expected_hash = compute_audit_hash(prev_h, env)
        assert rows[i].hash == expected_hash

    # Full automated chain verification
    is_valid, details = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is True
    assert details["total_records"] == 5
    assert details["head_hash"] == rows[-1].hash


# ─────────────────────────────────────────────────────────────────────────────
# 3. FAILURE DETECTION: EVENT MODIFICATION (PAYLOAD TAMPER)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_failure_detection_event_payload_tampered(test_db: AsyncSession):
    """
    FAILURE TEST: An adversary mutates an event payload in the database.
    VERIFY: Verification MUST detect the modification and pinpoint the failed sequence.
    """
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())

    for i in range(5):
        await record_audit_event(
            db=test_db,
            event_type=f"audit.step.{i}",
            user_id=user_id,
            team_id=team_id,
            ip="192.168.1.50",
            metadata={"step": i, "temperature": 85.0 + i},
        )

    rows = (await test_db.execute(select(AuditLog).order_by(asc(AuditLog.sequence_number)))).scalars().all()
    assert len(rows) == 5

    # Prior to tampering: chain is 100% valid
    valid_before, _ = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert valid_before is True

    # TAMPER: Change metadata of record #2 (index 2) directly in DB
    tampered_row = rows[2]
    tampered_row.event_data = {"step": 2, "temperature": 999.9}  # altered value!
    await test_db.commit()

    # VERIFY DETECTION: verification must fail with TAMPER_PAYLOAD_MISMATCH at sequence #3
    is_valid, details = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is False
    assert details["error"] == "TAMPER_PAYLOAD_MISMATCH"
    assert details["failed_sequence_number"] == 3
    assert details["recorded_hash"] == tampered_row.hash
    assert details["expected_hash"] != tampered_row.hash


# ─────────────────────────────────────────────────────────────────────────────
# 4. FAILURE DETECTION: HASH FORGERY
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_failure_detection_hash_forgery(test_db: AsyncSession):
    """
    FAILURE TEST: An attacker alters a record's hash to hide changes or forge state.
    VERIFY: Verification detects previous_hash link break on subsequent block.
    """
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())

    for i in range(4):
        await record_audit_event(
            db=test_db,
            event_type=f"auth.audit.{i}",
            user_id=user_id,
            team_id=team_id,
            ip="127.0.0.1",
            metadata={"cycle": i},
        )

    rows = (await test_db.execute(select(AuditLog).order_by(asc(AuditLog.sequence_number)))).scalars().all()

    # TAMPER: Corrupt hash of row index 1
    rows[1].hash = "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    await test_db.commit()

    is_valid, details = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is False
    # Will fail either on row 1 recalculation or row 2 previous_hash check
    assert details["error"] in ("TAMPER_PAYLOAD_MISMATCH", "CHAIN_BROKEN_PREVIOUS_HASH_MISMATCH")


# ─────────────────────────────────────────────────────────────────────────────
# 5. FAILURE DETECTION: EVENT DELETION / SEQUENCE GAP
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_failure_detection_event_deletion_detected(test_db: AsyncSession):
    """
    FAILURE TEST: An attacker deletes an intermediate audit log to conceal unauthorized activity.
    VERIFY: Verification detects both the sequence gap and the cryptographic hash mismatch.
    """
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())

    for i in range(6):
        await record_audit_event(
            db=test_db,
            event_type=f"operation.{i}",
            user_id=user_id,
            team_id=team_id,
            ip="10.1.1.1",
            metadata={"op_id": i},
        )

    # Initial check: valid
    assert (await verify_audit_db_chain(test_db, team_id=team_id)) is True

    # TAMPER: Delete record with sequence_number = 3
    await test_db.execute(delete(AuditLog).where(AuditLog.sequence_number == 3))
    await test_db.commit()

    # VERIFY DETECTION
    is_valid, details = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is False
    assert details["error"] == "SEQUENCE_GAP_DETECTED"
    assert details["expected_sequence"] == 3
    assert details["found_sequence"] == 4


# ─────────────────────────────────────────────────────────────────────────────
# 6. CONCURRENCY & FORK PREVENTION
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_concurrency_fork_prevention_under_high_load(test_db: AsyncSession):
    """
    CONCURRENCY TEST: 30 parallel coroutines submit audit events simultaneously.
    VERIFY:
      - Strictly monotonic sequence numbers: 1 through 30 with ZERO duplicates
      - ZERO sequence gaps or forks
      - Entire chain validates cryptographically from Genesis to Head
    """
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())
    total_events = 30

    tasks = [
        record_audit_event(
            db=test_db,
            event_type=f"concurrent.sim.{i}",
            user_id=user_id,
            team_id=team_id,
            ip="10.0.0.5",
            artifact_id=f"RUN-{i:04d}",
            metadata={"sim_index": i},
        )
        for i in range(total_events)
    ]

    results = await asyncio.gather(*tasks)
    assert len(results) == total_events

    # Read back all records
    res = await test_db.execute(
        select(AuditLog)
        .where(AuditLog.team_id == uuid.UUID(team_id))
        .order_by(asc(AuditLog.sequence_number))
    )
    rows = res.scalars().all()
    assert len(rows) == total_events

    # Verify strictly monotonic sequences without duplicates
    sequences = [r.sequence_number for r in rows]
    expected_sequences = list(range(1, total_events + 1))
    assert sequences == expected_sequences, f"Expected sequences {expected_sequences}, got {sequences}"

    # Verify no duplicate sequence numbers
    assert len(set(sequences)) == total_events

    # Verify complete cryptographic integrity
    is_valid, details = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is True, f"Chain verification failed with details: {details}"
    assert details["total_records"] == total_events


# ─────────────────────────────────────────────────────────────────────────────
# 7. TRANSACTIONAL OUTBOX & GUARANTEED DELIVERY
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_transactional_outbox_guaranteed_delivery_and_idempotency(test_db: AsyncSession):
    """
    OUTBOX TEST: Verify transactional outbox enqueuing, sequential processing,
    and deduplication via idempotency keys.
    """
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())
    idempotency_key_1 = f"idem-{uuid.uuid4()}"

    # 1. Enqueue 3 events into outbox
    ob1 = await enqueue_audit_event(
        db=test_db,
        event_type="JOB_QUEUED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="JOB-001",
        metadata={"priority": "high"},
        idempotency_key=idempotency_key_1,
    )
    assert ob1.status == "PENDING"

    # Idempotent re-enqueue with the same key should return existing entry without creating duplicate
    ob1_duplicate = await enqueue_audit_event(
        db=test_db,
        event_type="JOB_QUEUED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="JOB-001",
        metadata={"priority": "high"},
        idempotency_key=idempotency_key_1,
    )
    assert ob1.id == ob1_duplicate.id

    ob2 = await enqueue_audit_event(
        db=test_db,
        event_type="JOB_STARTED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="JOB-001",
        metadata={"worker_id": "w-1"},
    )
    ob3 = await enqueue_audit_event(
        db=test_db,
        event_type="JOB_COMPLETED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="JOB-001",
        metadata={"duration_ms": 1420},
    )

    # Check outbox has exactly 3 pending records
    pending_res = await test_db.execute(select(AuditOutbox).where(AuditOutbox.status == "PENDING"))
    pending_records = pending_res.scalars().all()
    assert len(pending_records) == 3

    # 2. Process outbox
    metrics = await process_audit_outbox(test_db, max_batch=10)
    assert metrics["processed"] == 3
    assert metrics["failed"] == 0

    # 3. Check outbox records are now PROCESSED
    processed_res = await test_db.execute(select(AuditOutbox).where(AuditOutbox.status == "PROCESSED"))
    processed_records = processed_res.scalars().all()
    assert len(processed_records) == 3

    # 4. Check audit_logs now contains the 3 corresponding rows linked in the hash chain
    audit_rows = (await test_db.execute(select(AuditLog).order_by(asc(AuditLog.sequence_number)))).scalars().all()
    assert len(audit_rows) == 3
    assert [r.event for r in audit_rows] == ["JOB_QUEUED", "JOB_STARTED", "JOB_COMPLETED"]

    # 5. Verify cryptographic validity of processed chain
    is_valid, _ = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is True


# ─────────────────────────────────────────────────────────────────────────────
# 8. ALL 11 ENGINEERING GOVERNANCE EVENTS VALIDATION
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_all_eleven_engineering_governance_events(test_db: AsyncSession):
    """
    VERIFY: Every single one of the 11 required engineering events:
      1. vehicle change
      2. setup change
      3. simulation
      4. optimization
      5. validation
      6. approval
      7. report
      8. export
      9. share
      10. deletion
      11. role change
    is recorded with metadata, sequence number, and verifiable cryptographic integrity.
    """
    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())

    governance_events = [
        ("VEHICLE_CREATED", "profile-99", {"name": "LMP1 Endurance", "mass": 900.0}),
        ("SETUP_CHANGED", "profile-99", {"stiffness_delta_pct": 5.2}),
        ("SIMULATION_RUN_CREATED", "RUN-000210", {"type": "quarter_car", "rms_accel": 0.45}),
        ("OPTIMIZATION_SUBMITTED", "OPT-5501", {"algorithm": "NSGA-II", "generations": 50}),
        ("VALIDATION_EXECUTED", "VNV-SUITE", {"passed_cases": 12, "failed_cases": 0}),
        ("REPORT_APPROVAL_SIGN_OFF", "DOC-2026-99", {"signoff": "APPROVED", "signature": "HMAC_SIG_OK"}),
        ("REPORT_GENERATED", "ISO-2631-REP", {"comfort_rating": "A"}),
        ("EXPORT_GENERATED", "QuarterCar.fmu", {"format": "fmu", "version": "2.0"}),
        ("REPORT_SHARED", "SHARE-TOKEN-77", {"visibility": "public_authenticated"}),
        ("VEHICLE_DELETED", "profile-99", {"reason": "superseded_by_v2"}),
        ("TEAM_ROLE_CHANGED", user_id, {"old_role": "ENGINEER", "new_role": "ADMIN"}),
    ]

    for event_type, artifact_id, meta in governance_events:
        await record_audit_event(
            db=test_db,
            event_type=event_type,
            user_id=user_id,
            team_id=team_id,
            artifact_id=artifact_id,
            metadata=meta,
        )

    rows = (await test_db.execute(select(AuditLog).order_by(asc(AuditLog.sequence_number)))).scalars().all()
    assert len(rows) == 11

    # Verify all event names in order
    recorded_events = [r.event for r in rows]
    expected_events = [e[0] for e in governance_events]
    assert recorded_events == expected_events

    # Verify all sequence numbers from 1 to 11
    assert [r.sequence_number for r in rows] == list(range(1, 12))

    # Verify complete cryptographic integrity
    is_valid, details = await verify_audit_db_chain_detailed(test_db, team_id=team_id)
    assert is_valid is True
    assert details["total_records"] == 11


# ─────────────────────────────────────────────────────────────────────────────
# 9. AUDIT API ENDPOINTS VERIFICATION
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_audit_api_routes_end_to_end(test_db: AsyncSession):
    """
    VERIFY: Full HTTP API route logic:
      - /api/v1/audit/logs (with search, category, artifact filters)
      - /api/v1/audit/verify (cryptographic verification)
      - /api/v1/audit/outbox/status & /api/v1/audit/outbox/flush
      - /api/v1/audit/export (CSV & JSON)
    """
    from unittest.mock import MagicMock
    from suspensionlab.backend.api.routes.audit_routes import (
        get_audit_logs,
        verify_chain,
        get_outbox_status,
        flush_outbox,
        export_audit_logs,
    )
    from suspensionlab.shared.models import PlanTier

    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())

    mock_user = MagicMock()
    mock_user.user_id = user_id
    mock_user.team_id = team_id
    mock_user.plan = PlanTier.ENTERPRISE

    # 1. Populate some events
    await record_audit_event(
        db=test_db,
        event_type="SIMULATION_RUN_CREATED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="RUN-000500",
        metadata={"lap_time": 78.4},
    )
    await record_audit_event(
        db=test_db,
        event_type="EXPORT_GENERATED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="model.fmu",
        metadata={"format": "fmu"},
    )

    # 2. Test get_audit_logs
    logs = await get_audit_logs(skip=0, limit=10, user=mock_user, db=test_db)
    assert len(logs) == 2
    assert logs[0].artifact_id in ("RUN-000500", "model.fmu")

    # Test filtering by artifact
    filtered_logs = await get_audit_logs(skip=0, limit=10, artifact_id="RUN-000500", user=mock_user, db=test_db)
    assert len(filtered_logs) == 1
    assert filtered_logs[0].artifact_id == "RUN-000500"

    # 3. Test verify_chain endpoint
    verif = await verify_chain(user=mock_user, db=test_db)
    assert verif.chain_integrity == "VERIFIED_VALID"
    assert verif.is_valid is True
    assert verif.total_records == 2

    # 4. Test outbox endpoints
    await enqueue_audit_event(
        db=test_db,
        event_type="ASYNC_EVENT",
        user_id=user_id,
        team_id=team_id,
        metadata={"data": 123},
    )
    status_resp = await get_outbox_status(user=mock_user, db=test_db)
    assert status_resp.pending == 1

    flush_resp = await flush_outbox(max_batch=10, user=mock_user, db=test_db)
    assert flush_resp["status"] == "ok"
    assert flush_resp["processed_metrics"]["processed"] == 1

    status_after = await get_outbox_status(user=mock_user, db=test_db)
    assert status_after.pending == 0
    assert status_after.processed >= 1

    # 5. Test export_audit_logs (CSV)
    csv_resp = await export_audit_logs(format="csv", user=mock_user, db=test_db)
    assert csv_resp.headers["X-Audit-Chain-Integrity"] == "VERIFIED_VALID"

    # Test export_audit_logs (JSON)
    json_resp = await export_audit_logs(format="json", user=mock_user, db=test_db)
    body = json.loads(json_resp.body.decode("utf-8"))
    assert body["chain_integrity"] == "VERIFIED_VALID"
    # The export body's total_records was renamed to records_exported when it turned out to
    # mean "rows in this file" rather than "rows in the ledger"; rows_in_ledger now carries the
    # other number. This test was the only reader of the old name.
    assert body["records_exported"] == 3
    assert body["rows_in_ledger"] == 3
    assert body["truncated"] is False
    assert body["verification_algorithm"] == "SHA-256 Tamper-Evident Hash Chain"


# ─────────────────────────────────────────────────────────────────────────────
# 9. REPLAY MAY NOT INVENT AN ISSUANCE
# ─────────────────────────────────────────────────────────────────────────────

async def _parked_failed_entry(test_db, event_type: str, artifact_id: str, metadata=None) -> AuditOutbox:
    """The row record_audit_event's fail-safe leaves behind when the audit write failed."""
    entry = AuditOutbox(
        idempotency_key=str(uuid.uuid4()),
        event_type=event_type,
        artifact_id=artifact_id,
        event_data=metadata or {"token": artifact_id},
        status="FAILED",
        last_error="Audit event recording failed: connection reset by peer",
        retry_count=1,
    )
    test_db.add(entry)
    await test_db.commit()
    return entry


@pytest.mark.asyncio
async def test_a_refused_artifact_gains_no_issued_row_on_flush(test_db):
    """A share that was refused must not appear in the ledger as issued after a flush.

    require_audit_event refuses the artifact when its audit row cannot be written, so the
    caller answered 503 and no share token ever left the building. The attempt is parked in
    the outbox as FAILED. The flush used to replay that row through record_audit_event, which
    put a REPORT_SHARED row in the tamper-evident chain for a share that does not exist: the
    trail then says the artifact was issued when it was refused.
    """
    token = "share-refused-0001"
    entry = await _parked_failed_entry(test_db, "REPORT_SHARED", token)

    metrics = await process_audit_outbox(test_db, max_batch=10)

    rows = (await test_db.execute(select(AuditLog).where(AuditLog.artifact_id == token))).scalars().all()
    assert rows == [], "a refused share must not gain an issued row on replay"
    assert metrics["processed"] == 0
    assert metrics["refused"] == 1
    await test_db.refresh(entry)
    assert entry.status == "DEAD_LETTER"
    assert "refused" in (entry.last_error or "")
    assert "never" in (entry.last_error or "")


@pytest.mark.asyncio
async def test_a_successful_retry_is_not_doubled_by_the_refusal_it_left_behind(test_db):
    """One artifact, one issuance row, even though the first attempt left a FAILED entry.

    The user retried and the retry went out, writing its own REPORT_SHARED row. The first
    attempt's parked entry is still in the outbox. A flush must recognise that the artifact
    and event are already recorded instead of writing a second row for the same share.
    """
    token = "share-issued-0002"
    await record_audit_event(db=test_db, event_type="REPORT_SHARED", artifact_id=token, metadata={"token": token})
    stale = await _parked_failed_entry(test_db, "REPORT_SHARED", token)

    metrics = await process_audit_outbox(test_db, max_batch=10)

    rows = (await test_db.execute(select(AuditLog).where(AuditLog.artifact_id == token))).scalars().all()
    assert len(rows) == 1, "a retry must not be double-rowed by the refusal it left behind"
    assert metrics["duplicate"] == 1
    assert metrics["processed"] == 0
    await test_db.refresh(stale)
    assert stale.status == "PROCESSED"
    assert "duplicate" in (stale.last_error or "")


@pytest.mark.asyncio
async def test_a_failed_non_issuance_event_still_replays(test_db):
    """The delivery guarantee is unchanged for events whose caller did not refuse.

    A caller that swallowed the audit failure still left its only record in the outbox, so a
    FAILED row for a non-issuance event must replay into the chain exactly as before.
    """
    entry = await _parked_failed_entry(test_db, "JOB_QUEUED", "JOB-0009", metadata={"duration_ms": 12})

    metrics = await process_audit_outbox(test_db, max_batch=10)

    assert metrics["processed"] == 1
    rows = (await test_db.execute(select(AuditLog).where(AuditLog.artifact_id == "JOB-0009"))).scalars().all()
    assert len(rows) == 1
    await test_db.refresh(entry)
    assert entry.status == "PROCESSED"


async def _parked_pending_entry(test_db, event_type: str, artifact_id: str, metadata=None) -> AuditOutbox:
    """The row enqueue_audit_event leaves behind for an event that is owed to the chain."""
    entry = AuditOutbox(
        idempotency_key=str(uuid.uuid4()),
        event_type=event_type,
        artifact_id=artifact_id,
        event_data=metadata or {},
        status="PENDING",
        retry_count=0,
    )
    test_db.add(entry)
    await test_db.commit()
    await test_db.refresh(entry)
    return entry


@pytest.mark.asyncio
async def test_a_replay_whose_status_update_was_lost_does_not_write_the_row_twice(test_db):
    """The flush writes the row and marks the entry in two commits; only the second may be lost.

    A flush that dies between the ledger commit and the status commit leaves a PENDING entry
    whose row is already in the chain. The next pass replayed it and wrote the row a second
    time, for every event type, so one event could be counted twice in a log that still
    verified. The row an entry produces is identified by the timestamp the replay stamps on
    it, which is the entry's own created_at.
    """
    artifact = "vnv-all"
    metadata = {"passed_cases": 12, "failed_cases": 0}
    entry = await _parked_pending_entry(test_db, "VALIDATION_EXECUTED", artifact, metadata)
    # Exactly the row the replay writes, written before the replay gets to mark the entry.
    seeded = [
        await record_audit_event(
            db=test_db,
            event_type="VALIDATION_EXECUTED",
            artifact_id=artifact,
            metadata=metadata,
            timestamp=entry.created_at,
        )
    ]
    parked = [entry]
    # The entries this pass owes a row to: the ones whose row is not already in the chain.
    seeded_at = {row.timestamp for row in seeded}
    needing_a_row = [e for e in parked if e.created_at not in seeded_at]

    metrics = await process_audit_outbox(test_db, max_batch=10)

    rows = (await test_db.execute(select(AuditLog).where(AuditLog.artifact_id == artifact))).scalars().all()
    assert len(rows) == len(seeded), (
        "an entry whose row is already in the chain must not write it again: "
        f"{len(seeded)} row(s) were seeded and the chain holds {len(rows)}"
    )
    assert metrics["duplicate"] == len(parked)
    assert metrics["processed"] == len(needing_a_row)
    await test_db.refresh(entry)
    assert entry.status == "PROCESSED"
    assert "duplicate" in (entry.last_error or "")


@pytest.mark.asyncio
async def test_a_second_genuine_validation_run_still_gets_its_own_row(test_db):
    """Two real runs of the same case are two events, not a replay.

    VALIDATION_EXECUTED carries a label that repeats ("vnv-all" for a run over every model),
    and so do EXPORT_GENERATED and the blind-session events. A duplicate test that matched on
    artifact and event alone would treat the second run as a replay and never write its row,
    which is a lost event in a log that is supposed to be tamper evident. The entry's
    timestamp is its own, so the second run still gets a row of its own.
    """
    artifact = "vnv-all"
    seeded = [
        await record_audit_event(
            db=test_db,
            event_type="VALIDATION_EXECUTED",
            artifact_id=artifact,
            metadata={"passed_cases": 12, "failed_cases": 0},
        )
    ]
    entry = await _parked_pending_entry(
        test_db, "VALIDATION_EXECUTED", artifact, {"passed_cases": 13, "failed_cases": 0}
    )
    parked = [entry]
    seeded_at = {row.timestamp for row in seeded}
    needing_a_row = [e for e in parked if e.created_at not in seeded_at]

    metrics = await process_audit_outbox(test_db, max_batch=10)

    rows = (await test_db.execute(select(AuditLog).where(AuditLog.artifact_id == artifact))).scalars().all()
    assert len(rows) == len(seeded) + len(parked), (
        "a second genuine run must get its own row: "
        f"{len(seeded)} seeded plus {len(parked)} replayed, and the chain holds {len(rows)}"
    )
    assert metrics["processed"] == len(needing_a_row)
    assert metrics["duplicate"] == len(parked) - len(needing_a_row)
    await test_db.refresh(entry)
    assert entry.status == "PROCESSED"


@pytest.mark.asyncio
async def test_a_pending_gated_entry_that_fails_in_the_flush_is_retried_not_refused(test_db, monkeypatch):
    """A share that WAS issued must not be dead-lettered as refused when a replay hiccups.

    The entry here is the good case: a genuine PENDING REPORT_SHARED, written inside the
    caller's committed transaction, for a share that really went out. The replay throws once on
    a transient error. The flush used to record that as FAILED, which is the same status the
    fail-safe writes for a refusal, so the next pass read it as "refused, never issued" and
    dead-lettered it. The share stayed issued, no audit row was ever written for it, and the
    reason recorded was false.
    """
    from suspensionlab.backend.security import audit as audit_module

    token = "share-real-1"
    entry = await enqueue_audit_event(
        db=test_db, event_type="REPORT_SHARED", artifact_id=token, metadata={"token": token}
    )
    assert entry.status == "PENDING"

    real_record = audit_module.record_audit_event
    state = {"calls": 0}

    async def flaky_record(**kwargs):
        state["calls"] += 1
        if state["calls"] == 1:
            raise RuntimeError("connection reset by peer")
        return await real_record(**kwargs)

    monkeypatch.setattr(audit_module, "record_audit_event", flaky_record)

    first = await process_audit_outbox(test_db, max_batch=10)

    assert not first["processed"], "the replay threw, so nothing can have been written"
    assert first["failed"], "a replay failure is a retry, not a refusal"
    assert not first["refused"]
    await test_db.refresh(entry)
    assert entry.status == "PENDING", (
        f"a gated entry that failed to replay was marked {entry.status!r}, which is the status "
        "the next pass reads as a refusal"
    )

    monkeypatch.setattr(audit_module, "record_audit_event", real_record)
    second = await process_audit_outbox(test_db, max_batch=10)

    assert second["processed"], "the second pass must replay the entry that failed the first"
    assert not second["refused"]
    await test_db.refresh(entry)
    assert entry.status == "PROCESSED"
    rows = (
        await test_db.execute(select(AuditLog).where(AuditLog.artifact_id == token))
    ).scalars().all()
    assert rows, "the share was issued, so its issuance row must exist"


# ─────────────────────────────────────────────────────────────────────────────
# 10. THE STATUS ENDPOINT MUST SEE A REFUSAL, AND VERIFY MUST SAY WHAT IT CANNOT PROVE
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_outbox_status_counts_a_refusal_and_reports_unhealthy(test_db):
    """A refusal is a state the operator has to see, not a row that hides from the counts.

    record_audit_event's fail-safe writes REFUSED for a refusal-gated event: a share or report
    the customer asked for was refused because its audit write failed. The status endpoint
    counted only pending/processed/failed/dead_letter, so it answered healthy=true with every
    count at zero while that refusal waited to be dead-lettered.
    """
    from unittest.mock import MagicMock
    from suspensionlab.backend.api.routes.audit_routes import get_outbox_status
    from suspensionlab.shared.models import PlanTier

    user = MagicMock()
    user.user_id = str(uuid.uuid4())
    user.team_id = str(uuid.uuid4())
    user.plan = PlanTier.ENTERPRISE
    user.can = lambda perm: True

    test_db.add(AuditOutbox(
        idempotency_key=str(uuid.uuid4()),
        event_type="REPORT_SHARED",
        artifact_id="share-refused-42",
        event_data={"token": "share-refused-42"},
        status="REFUSED",
        last_error="Audit event recording failed: connection reset by peer",
        retry_count=1,
    ))
    await test_db.commit()

    status = await get_outbox_status(user=user, db=test_db)

    assert status.refused == 1, "a refused row must appear in the counts"
    assert status.healthy is False, (
        "a pending refusal means a customer-visible artifact was refused and still needs a "
        "human; the endpoint must not call that healthy"
    )


@pytest.mark.asyncio
async def test_verify_says_what_a_valid_chain_does_not_attest(test_db):
    """A valid chain is a statement about the rows it holds, not about the ones it lacks."""
    from unittest.mock import MagicMock
    from suspensionlab.backend.api.routes.audit_routes import verify_chain
    from suspensionlab.shared.models import PlanTier

    user_id = str(uuid.uuid4())
    team_id = str(uuid.uuid4())
    user = MagicMock()
    user.user_id = user_id
    user.team_id = team_id
    user.plan = PlanTier.ENTERPRISE
    user.can = lambda perm: True

    await record_audit_event(
        db=test_db,
        event_type="SIMULATION_RUN_CREATED",
        user_id=user_id,
        team_id=team_id,
        artifact_id="RUN-ATT-1",
        metadata={"note": "attestation probe"},
    )

    result = await verify_chain(user=user, db=test_db)

    assert result.is_valid
    assert result.attestation, "the verify response must carry the sentence"
    assert "does not attest" in result.attestation
    assert str(result.total_records) in result.attestation, (
        "the sentence must name how many records the verification covered"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 11. AN EXPORT MUST SAY WHAT IT LEFT OUT
# ─────────────────────────────────────────────────────────────────────────────

async def _export_user():
    from unittest.mock import MagicMock
    from suspensionlab.shared.models import PlanTier

    user = MagicMock()
    user.user_id = str(uuid.uuid4())
    user.team_id = str(uuid.uuid4())
    user.plan = PlanTier.ENTERPRISE
    user.can = lambda perm: True
    return user


@pytest.mark.asyncio
async def test_export_reports_the_rows_it_did_not_include(test_db, monkeypatch):
    """The export is capped and ordered oldest first, so it drops the newest rows.

    It used to report `total_records: len(logs)` - the exported count, labelled as the total -
    next to VERIFIED_VALID, with nothing saying the cap had bitten. Nothing read that field
    (the audit page downloads the JSON as a file), so it is now records_exported and the body
    carries rows_in_ledger and truncated beside it.
    """
    from suspensionlab.backend.api.routes import audit_routes

    user = await _export_user()
    for i in range(5):
        await record_audit_event(
            db=test_db, event_type="SIMULATION_RUN_CREATED", user_id=user.user_id,
            team_id=user.team_id, artifact_id=f"RUN-EXP-{i}", metadata={"i": i},
        )

    monkeypatch.setattr(audit_routes, "_EXPORT_ROW_CAP", 3)
    resp = await audit_routes.export_audit_logs(format="json", user=user, db=test_db)
    body = json.loads(resp.body.decode("utf-8"))

    assert body["records_exported"] == 3
    assert body["rows_in_ledger"] == 5
    assert body["truncated"] is True, "the cap bit, so the file must say so"
    assert "total_records" not in body, (
        "total_records said the exported count while reading as the ledger's size"
    )
    assert "whole scope" in body["chain_verified_scope"], (
        "the stamp must name what it verified, not imply per-row provenance"
    )
    assert [r["sequence_number"] for r in body["records"]] == [1, 2, 3]


@pytest.mark.asyncio
async def test_export_csv_carries_the_counts_and_names_its_scope(test_db, monkeypatch):
    """The CSV has no room for a body, so the truth goes in headers and in the column name."""
    from suspensionlab.backend.api.routes import audit_routes

    user = await _export_user()
    for i in range(2):
        await record_audit_event(
            db=test_db, event_type="SIMULATION_RUN_CREATED", user_id=user.user_id,
            team_id=user.team_id, artifact_id=f"RUN-CSV-{i}", metadata={"i": i},
        )

    monkeypatch.setattr(audit_routes, "_EXPORT_ROW_CAP", 10)
    resp = await audit_routes.export_audit_logs(format="csv", user=user, db=test_db)
    text = ""
    async for chunk in resp.body_iterator:
        text += chunk.decode("utf-8") if isinstance(chunk, (bytes, bytearray)) else chunk

    assert resp.headers["X-Audit-Rows-Exported"] == "2"
    assert resp.headers["X-Audit-Rows-In-Ledger"] == "2"
    assert resp.headers["X-Audit-Truncated"] == "false"
    header_line = text.splitlines()[0]
    assert "Chain Integrity (scope)" in header_line, (
        "a per-row column called Chain Integrity implies per-row provenance it does not have"
    )
    assert "in-scope records" in text, "each row must name the scope the stamp covers"
