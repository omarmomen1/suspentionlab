"""
tests/test_evidence_graph_integer_key_resolution.py
===================================================
Regression test for the Evidence Graph read path that failed in production on
2026-12-08 (03:24:40Z and 03:28:49Z):

    asyncpg.exceptions.UndefinedFunctionError:
        operator does not exist: integer = character varying

``EvidenceGraphService.validate_endpoint`` resolves a polymorphic
``(entity_type, entity_id)`` locator by OR-ing comparisons onto every key
column of the target model. It used to add both forms of the identifier to
every key column, whatever the column's type:

    session_code   = '381'   -- text column, text bind   (fine)
    session_code   =  381    -- text column, integer bind (character varying = integer)
    session_number = '381'   -- integer column, text bind (integer = character varying)
    session_number =  381    -- integer column, integer bind (fine)

Postgres has no implicit cast between ``integer`` and ``character varying`` and
rejects the whole statement at parse time, so *every* traversal rooted at an
entity type with a numeric key column raised instead of resolving its root:
TelemetrySession, Investigation, SimulationRun, SetupComparison, Optimization,
BlindValidation and Approval.

SQLite, which the rest of the suite uses, applies type affinity and coerces
both mismatches, so no existing test could see it.

The Postgres-backed tests below skip when the configured database is SQLite,
because that database cannot reproduce the defect. CI's Python Unit Tests job
runs the suite with ``DATABASE_URL`` pointing at Postgres, where they do run.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import suspensionlab.backend.database.models  # noqa: F401  (register every model)
from suspensionlab.backend.database.core import Base, SessionLocal, engine
from suspensionlab.backend.database.models.decision_loop import (
    InvestigationRecord,
    TelemetrySessionRecord,
)
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.services.evidence_graph_service import (
    EntityNotFoundError,
    EvidenceGraphService,
)

# A session number / investigation number / run sequence that no fixture or
# migration uses, so these rows can be inserted and removed without colliding.
SEED_NUMBER = 987654


def _require_postgres() -> None:
    if not str(engine.url).startswith("postgresql"):
        pytest.skip(
            "requires a real Postgres: SQLite coerces integer/varchar comparisons, "
            "which is why this defect only surfaced in production"
        )


def _seed_entities(user_id: uuid.UUID, team_id: uuid.UUID) -> dict:
    """One entity per key-column shape: numeric key, text code, plus a run label."""
    return {
        "telemetry": TelemetrySessionRecord(
            id=uuid.uuid4(),
            session_number=SEED_NUMBER,
            session_code=f"TS-{SEED_NUMBER}",
            channels={},
            summary_metrics={},
            artifact_hash=f"h-ts-{SEED_NUMBER}",
            user_id=user_id,
            team_id=team_id,
        ),
        "investigation": InvestigationRecord(
            id=uuid.uuid4(),
            investigation_number=SEED_NUMBER,
            investigation_code=f"INV-{SEED_NUMBER}",
            session_code=f"TS-{SEED_NUMBER}",
            detection_type="PITCH_OSCILLATION",
            symptom="Porpoising",
            evidence_snapshot={},
            artifact_hash=f"h-inv-{SEED_NUMBER}",
            user_id=user_id,
            team_id=team_id,
        ),
        "run": SimulationRun(
            id=uuid.uuid4(),
            label=f"RUN-{SEED_NUMBER}",
            seq=SEED_NUMBER,
            simulation_type="quarter_car",
            params={},
            result={},
            software_version="1.0",
            physics_version="1.0",
            solver_version="1.0",
            params_hash=f"h-p-{SEED_NUMBER}",
            result_hash=f"h-run-{SEED_NUMBER}",
            user_id=user_id,
            team_id=team_id,
        ),
    }


@pytest.fixture
async def sqlite_session():
    """Isolated in-memory SQLite session (runs everywhere)."""
    sqlite_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with sqlite_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(sqlite_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session
    await sqlite_engine.dispose()


@pytest.fixture
async def postgres_session():
    """Session on the configured database, which must be Postgres."""
    _require_postgres()
    async with SessionLocal() as session:
        yield session


async def _seed_records(session: AsyncSession):
    user_id = uuid.uuid4()
    team_id = uuid.uuid4()
    records = _seed_entities(user_id, team_id)
    ids = [r.id for r in records.values()]
    for record in records.values():
        session.add(record)
    await session.commit()
    return records, ids


async def _remove(session: AsyncSession, ids) -> None:
    await session.rollback()
    for model in (TelemetrySessionRecord, InvestigationRecord, SimulationRun):
        await session.execute(delete(model).where(model.id.in_(ids)))
    await session.commit()


# ── Portable behaviour (SQLite): the lookup still finds the entity by every
#    identifier form it supported before, so the type-aware bind keeps the
#    service's semantics.
@pytest.mark.parametrize(
    "entity_type,identifier_kind",
    [
        ("TelemetrySession", "number"),
        ("TelemetrySession", "code"),
        ("TelemetrySession", "uuid"),
        ("Investigation", "number"),
        ("Investigation", "code"),
        ("SimulationRun", "seq"),
        ("SimulationRun", "label"),
        ("SimulationRun", "uuid"),
    ],
)
async def test_validate_endpoint_resolves_every_identifier_form(
    sqlite_session: AsyncSession, entity_type: str, identifier_kind: str
):
    records, ids = await _seed_records(sqlite_session)
    record = {
        "TelemetrySession": records["telemetry"],
        "Investigation": records["investigation"],
        "SimulationRun": records["run"],
    }[entity_type]
    identifier = {
        "number": str(SEED_NUMBER),
        "seq": str(SEED_NUMBER),
        "code": f"TS-{SEED_NUMBER}" if entity_type == "TelemetrySession" else f"INV-{SEED_NUMBER}",
        "label": f"RUN-{SEED_NUMBER}",
        "uuid": str(record.id),
    }[identifier_kind]

    try:
        resolution = await EvidenceGraphService.validate_endpoint(
            db=sqlite_session, entity_type=entity_type, entity_id=identifier
        )
        assert str(resolution.record.id) == str(record.id)
    finally:
        await _remove(sqlite_session, ids)


# ── The production defect: Postgres refuses the integer/varchar comparison.
@pytest.mark.parametrize(
    "entity_type",
    ["TelemetrySession", "Investigation", "SimulationRun"],
)
async def test_validate_endpoint_resolves_numeric_key_on_postgres(
    postgres_session: AsyncSession, entity_type: str
):
    """Rooted at an entity with a numeric key column, resolution used to raise
    UndefinedFunctionError: operator does not exist: integer = character varying."""
    records, ids = await _seed_records(postgres_session)
    record = {
        "TelemetrySession": records["telemetry"],
        "Investigation": records["investigation"],
        "SimulationRun": records["run"],
    }[entity_type]

    try:
        resolution = await EvidenceGraphService.validate_endpoint(
            db=postgres_session, entity_type=entity_type, entity_id=str(SEED_NUMBER)
        )
        assert str(resolution.record.id) == str(record.id)
    finally:
        await _remove(postgres_session, ids)


@pytest.mark.parametrize(
    "entity_type,identifier",
    [
        ("TelemetrySession", f"TS-{SEED_NUMBER}"),
        ("Investigation", f"INV-{SEED_NUMBER}"),
        ("SimulationRun", f"RUN-{SEED_NUMBER}"),
        ("TelemetrySession", "__uuid__"),
    ],
)
async def test_validate_endpoint_resolves_non_numeric_identifier_on_postgres(
    postgres_session: AsyncSession, entity_type: str, identifier: str
):
    """A text code or a UUID must resolve too: the old code also bound an
    integer against the text key column (character varying = integer)."""
    records, ids = await _seed_records(postgres_session)
    record = {
        "TelemetrySession": records["telemetry"],
        "Investigation": records["investigation"],
        "SimulationRun": records["run"],
    }[entity_type]
    if identifier == "__uuid__":
        identifier = str(record.id)

    try:
        resolution = await EvidenceGraphService.validate_endpoint(
            db=postgres_session, entity_type=entity_type, entity_id=identifier
        )
        assert str(resolution.record.id) == str(record.id)
    finally:
        await _remove(postgres_session, ids)


async def test_validate_endpoint_unknown_numeric_identifier_is_not_found_on_postgres(
    postgres_session: AsyncSession,
):
    """An identifier that matches nothing is a clean EntityNotFoundError, never a
    database type error."""
    records, ids = await _seed_records(postgres_session)
    try:
        with pytest.raises(EntityNotFoundError):
            await EvidenceGraphService.validate_endpoint(
                db=postgres_session, entity_type="TelemetrySession", entity_id="123456789"
            )
    finally:
        await _remove(postgres_session, ids)
