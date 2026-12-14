"""
tests/test_audit_scoped_verification.py
=======================================
The /audit verify endpoint, on the ledger shape production actually has.

Sequence numbers are allocated per sequence space: one space per team, plus a
single shared space for every account that belongs to no team. Two teamless
accounts therefore interleave in one sequence, and a verifier scoped to one
account's rows used to demand gap-free numbers, so it reported
SEQUENCE_GAP_DETECTED on a healthy ledger, with total_records 0 beside a list of
records that all verified individually.

These tests pin both halves of the fix:
  * interleaved accounts verify as valid, and total_records counts the rows the
    page lists;
  * nothing is softened: a payload edit, a forged link, or a deleted row (this
    account's or another account's) still fails.
"""
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select, asc, delete
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.audit import AuditLog
from suspensionlab.backend.security.audit import (
    build_canonical_audit_envelope,
    compute_audit_hash,
    record_audit_event,
    verify_audit_db_chain,
    verify_audit_db_chain_detailed,
    verify_audit_hash_chain_detailed,
)


@pytest_asyncio.fixture
async def test_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


async def _interleave_two_teamless_accounts(db: AsyncSession) -> tuple[str, str]:
    """u1 owns sequences 1-3 and 7-8; u2 owns 4-6, in the one shared space."""
    u1, u2 = str(uuid.uuid4()), str(uuid.uuid4())
    plan = [
        (u1, "LOGIN_SUCCESS"),
        (u1, "SIMULATION_START"),
        (u1, "SIMULATION_COMPLETE"),
        (u2, "LOGIN_SUCCESS"),
        (u2, "SIMULATION_START"),
        (u2, "SIMULATION_COMPLETE"),
        (u1, "EXPORT_PDF"),
        (u1, "LOGOUT"),
    ]
    for user_id, event in plan:
        await record_audit_event(
            db=db, event_type=event, user_id=user_id, ip="10.0.0.1", metadata={"event": event}
        )
    return u1, u2


async def _rows(db: AsyncSession) -> list[AuditLog]:
    res = await db.execute(select(AuditLog).order_by(asc(AuditLog.sequence_number), asc(AuditLog.id)))
    return list(res.scalars().all())


# ─────────────────────────────────────────────────────────────────────────────
# 1. THE REPORTED FAULT: interleaved accounts must verify valid
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_interleaved_teamless_accounts_verify_valid(test_db: AsyncSession):
    u1, u2 = await _interleave_two_teamless_accounts(test_db)
    rows = await _rows(test_db)
    assert [(r.sequence_number, "u1" if str(r.user_id) == u1 else "u2") for r in rows] == [
        (1, "u1"), (2, "u1"), (3, "u1"), (4, "u2"), (5, "u2"), (6, "u2"), (7, "u1"), (8, "u1"),
    ]

    # The ledger's own chain is intact: contiguous, every link resolves.
    is_valid, details = await verify_audit_db_chain_detailed(test_db)
    assert is_valid is True
    assert details["total_records"] == 8

    # Each account's scoped view verifies too, and counts its own rows.
    ok_u1, det_u1 = await verify_audit_db_chain_detailed(test_db, user_id=u1)
    ok_u2, det_u2 = await verify_audit_db_chain_detailed(test_db, user_id=u2)
    assert ok_u1 is True, det_u1
    assert ok_u2 is True, det_u2
    assert det_u1["total_records"] == 5
    assert det_u2["total_records"] == 3
    assert det_u1["head_hash"] == rows[7].hash
    assert det_u2["head_hash"] == rows[5].hash

    # The three numbers between u1's rows belong to u2, and the space scan proves it.
    assert det_u1["scope"]["interleaved_records"] == 3
    assert det_u1["scope"]["sequence_span"] == [1, 8]
    assert det_u1["scope"]["sequence_spaces"]["shared"]["status"] == "VERIFIED"


@pytest.mark.asyncio
async def test_verify_endpoint_counts_the_rows_it_verifies(test_db: AsyncSession):
    """The reported screen: 26 records listed beside 'LEDGER DEPTH 0 Blocks'."""
    from unittest.mock import MagicMock
    from suspensionlab.backend.api.routes.audit_routes import get_audit_logs, verify_chain
    from suspensionlab.shared.models import PlanTier

    u1, _u2 = await _interleave_two_teamless_accounts(test_db)

    mock_user = MagicMock()
    mock_user.user_id = u1
    mock_user.team_id = None
    mock_user.plan = PlanTier.PRO

    listed = await get_audit_logs(skip=0, limit=50, user=mock_user, db=test_db)
    result = await verify_chain(user=mock_user, db=test_db)

    assert len(listed) == 5
    assert result.chain_integrity == "VERIFIED_VALID"
    assert result.is_valid is True
    assert result.total_records == len(listed), "the depth card must count the rows the page lists"
    assert result.error_details is None
    assert result.head_hash == listed[0].hash
    assert result.scope["interleaved_records"] == 3


# ─────────────────────────────────────────────────────────────────────────────
# 2. NOT SOFTENED: real faults still fail
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_deleted_row_between_this_accounts_rows_still_fails(test_db: AsyncSession):
    """A hole in the ledger is still tampering, even when it sits between this account's rows."""
    u1, _u2 = await _interleave_two_teamless_accounts(test_db)
    await test_db.execute(delete(AuditLog).where(AuditLog.sequence_number == 4))
    await test_db.commit()

    is_valid, details = await verify_audit_db_chain_detailed(test_db, user_id=u1)
    assert is_valid is False
    assert details["error"] == "SEQUENCE_GAP_DETECTED"
    assert details["failed_sequence_number"] == 5
    assert details["expected_sequence"] == 4
    assert details["total_records"] == 5


@pytest.mark.asyncio
async def test_payload_tamper_in_scoped_rows_still_fails(test_db: AsyncSession):
    u1, _u2 = await _interleave_two_teamless_accounts(test_db)
    rows = await _rows(test_db)
    rows[1].event_data = {"event": "SIMULATION_START", "tampered": True}
    await test_db.commit()

    is_valid, details = await verify_audit_db_chain_detailed(test_db, user_id=u1)
    assert is_valid is False
    assert details["error"] == "TAMPER_PAYLOAD_MISMATCH"
    assert details["failed_sequence_number"] == 2
    assert details["recorded_hash"] == rows[1].hash


@pytest.mark.asyncio
async def test_forged_previous_hash_still_fails(test_db: AsyncSession):
    """A row rehashed against a link that is not its predecessor is still a break."""
    u1, _u2 = await _interleave_two_teamless_accounts(test_db)
    rows = await _rows(test_db)
    victim = rows[6]  # u1's EXPORT_PDF at sequence 7
    forged_prev = "a" * 64
    envelope = build_canonical_audit_envelope(
        event_type=victim.event,
        user_id=str(victim.user_id),
        team_id=None,
        organization_id=None,
        ip=victim.ip,
        artifact_id=victim.artifact_id,
        sequence_number=victim.sequence_number,
        timestamp=victim.timestamp,
        event_data=victim.event_data or {},
    )
    victim.previous_hash = forged_prev
    victim.hash = compute_audit_hash(forged_prev, envelope)  # self-consistent, wrong link
    await test_db.commit()

    is_valid, details = await verify_audit_db_chain_detailed(test_db, user_id=u1)
    assert is_valid is False
    assert details["error"] == "HASH_CHAIN_LINKAGE_BROKEN"
    assert details["failed_sequence_number"] == 7
    assert details["expected_previous_hash"] == rows[5].hash
    assert details["recorded_previous_hash"] == forged_prev


@pytest.mark.asyncio
async def test_team_space_deletion_still_fails(test_db: AsyncSession):
    """Team rows are one contiguous space; the team view stays strict."""
    team_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    for i in range(4):
        await record_audit_event(
            db=test_db, event_type=f"team.event.{i}", user_id=user_id, team_id=team_id,
            metadata={"i": i},
        )
    assert await verify_audit_db_chain(test_db, team_id=team_id, user_id=user_id) is True

    await test_db.execute(delete(AuditLog).where(AuditLog.sequence_number == 2))
    await test_db.commit()

    is_valid, details = await verify_audit_db_chain_detailed(
        test_db, team_id=team_id, user_id=user_id
    )
    assert is_valid is False
    assert details["error"] == "SEQUENCE_GAP_DETECTED"
    assert details["total_records"] == 3


@pytest.mark.asyncio
async def test_whole_ledger_gap_is_reported_with_a_record_count(test_db: AsyncSession):
    """The in-memory chain verifier still reports gaps, and now always says how many rows it read."""
    u1, _u2 = await _interleave_two_teamless_accounts(test_db)
    rows = await _rows(test_db)
    records = [
        {
            "id": str(r.id),
            "sequence_number": r.sequence_number,
            "event": r.event,
            "user_id": str(r.user_id) if r.user_id else None,
            "team_id": None,
            "organization_id": None,
            "ip": r.ip,
            "artifact_id": r.artifact_id,
            "timestamp": r.timestamp.isoformat() if r.timestamp else "",
            "event_data": r.event_data or {},
            "previous_hash": r.previous_hash or "GENESIS",
            "hash": r.hash or "",
        }
        for r in rows
    ]
    ok, det = verify_audit_hash_chain_detailed(records)
    assert ok is True and det["total_records"] == 8

    gapped = records[:3] + records[4:]
    ok, det = verify_audit_hash_chain_detailed(gapped)
    assert ok is False
    assert det["error"] == "SEQUENCE_GAP_DETECTED"
    assert det["total_records"] == len(gapped)


# ─────────────────────────────────────────────────────────────────────────────
# 3. WRITE-TIME GUARD: an id in another textual form cannot create a bad row
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_user_id_textual_form_is_canonicalised_before_hashing(test_db: AsyncSession):
    """
    The hash covers the string form of the user id. A caller that supplied a bare
    hex id used to write a row the verifier could never reproduce. Writes now
    canonicalise the id, so the row hashes the way it will be read back.
    Existing rows are not rehashed.
    """
    bare_hex = uuid.uuid4().hex                      # no dashes: the broken form
    dashed = str(uuid.UUID(bare_hex))                # what the verifier reads back

    await record_audit_event(db=test_db, event_type="LOGIN_SUCCESS", user_id=bare_hex, metadata={"n": 1})
    await record_audit_event(db=test_db, event_type="LOGOUT", user_id=dashed, metadata={"n": 2})

    rows = await _rows(test_db)
    assert [str(r.user_id) for r in rows] == [dashed, dashed]

    is_valid, details = await verify_audit_db_chain_detailed(test_db, user_id=dashed)
    assert is_valid is True, details
    assert details["total_records"] == 2


# ─────────────────────────────────────────────────────────────────────────────
# 4. A FORK IS NAMED AS A FORK, NOT AS A GAP
# ─────────────────────────────────────────────────────────────────────────────

async def _two_clean_rows(db: AsyncSession) -> tuple[AuditLog, AuditLog]:
    """A healthy two-row chain in the shared teamless space."""
    user_id = str(uuid.uuid4())
    for event in ("LOGIN_SUCCESS", "SIMULATION_START"):
        await record_audit_event(
            db=db, event_type=event, user_id=user_id, ip="10.0.0.1", metadata={"event": event}
        )
    parent, taken = await _rows(db)
    return parent, taken


async def _fork_at(db: AsyncSession, parent: AuditLog, taken: AuditLog) -> AuditLog:
    """
    Add the row shape two pods produce when both take the same sequence number:
    a second row at that number, internally consistent, linking to the same
    predecessor. record_audit_event cannot build this from one process - the
    lock serialises a single event loop - which is why it is written by hand.
    """
    rival_data = {"event": "EXPORT_PDF"}
    envelope = build_canonical_audit_envelope(
        event_type="EXPORT_PDF",
        user_id=str(taken.user_id),
        team_id=None,
        organization_id=None,
        ip="10.0.0.2",
        artifact_id=None,
        sequence_number=taken.sequence_number,
        timestamp=taken.timestamp,
        event_data=rival_data,
    )
    rival = AuditLog(
        sequence_number=taken.sequence_number,
        event="EXPORT_PDF",
        user_id=taken.user_id,
        ip="10.0.0.2",
        timestamp=taken.timestamp,
        event_data=rival_data,
        previous_hash=parent.hash,
        hash=compute_audit_hash(parent.hash, envelope),
    )
    db.add(rival)
    await db.commit()
    return rival


@pytest.mark.asyncio
async def test_a_forked_sequence_is_named_as_a_fork(test_db: AsyncSession):
    """
    Two writers taking the same number is a fork, not a gap. A gap says a row is
    missing; a fork says two rows claim one number and the chain has two branches.
    They are different findings with different consequences, so the verifier must
    say which one it found rather than reporting both as "expected N+1, found N".
    """
    parent, taken = await _two_clean_rows(test_db)
    assert await verify_audit_db_chain(test_db) is True

    await _fork_at(test_db, parent, taken)
    rows = await _rows(test_db)
    forked = [r for r in rows if r.sequence_number == taken.sequence_number]

    is_valid, details = await verify_audit_db_chain_detailed(test_db)

    assert len(forked) == 2, "the fixture must put two rows on one sequence number"
    assert (is_valid, details["error"]) == (False, "SEQUENCE_FORK_DETECTED"), details
    assert details["failed_sequence_number"] == taken.sequence_number
