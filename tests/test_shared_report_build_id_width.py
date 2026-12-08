"""
tests/test_shared_report_build_id_width.py
==========================================
`POST /api/v1/reports/create_from_run` answered 500 in CI with a real Postgres
under it:

    asyncpg.exceptions.DataError: value too long for type character varying(32)

``report_service.create_from_run`` writes ``software_version=SOFTWARE_BUILD``,
and ``SOFTWARE_BUILD`` is ``resolve_build_id()``: the value of GIT_COMMIT,
VERCEL_GIT_COMMIT_SHA, SOURCE_COMMIT, COMMIT_SHA or GITHUB_SHA, whichever is set.
In CI and in the deployed image that is a 40-character git commit. The column was
``varchar(32)``.

Nothing caught it because SQLite ignores a column's declared length, so every
test that ran on SQLite wrote a 40-character commit into a 32-character column
and passed.

The tests below assert the width the value actually needs, and then write one.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

import suspensionlab.backend.database.models  # noqa: F401  (register every model)
from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.shared_report import SharedReport

#: The width a git commit id needs. SHA-1 is 40, SHA-256 is 64; the column is 64.
COMMIT_ID = "c35846e0aaf05e7d0a36496981bec95dc18a0cb3"


def test_the_column_is_wide_enough_for_a_commit_id():
    column = Base.metadata.tables["shared_reports"].columns["software_version"]
    assert column.type.length >= len(COMMIT_ID), (
        "shared_reports.software_version is declared "
        f"String({column.type.length}) but resolve_build_id() returns a "
        f"{len(COMMIT_ID)}-character commit id; Postgres rejects the insert and "
        "SQLite hides it"
    )


@pytest.fixture
async def report_session():
    """A session on DATABASE_URL, skipped unless it is PostgreSQL.

    SQLite cannot fail this test, which is the entire reason the defect shipped.
    """
    from suspensionlab.backend.database.core import engine

    if not str(engine.url).startswith("postgresql"):
        pytest.skip(
            "requires PostgreSQL: SQLite ignores the column length this test is "
            f"about; DATABASE_URL is {engine.url.drivername}"
        )

    async with engine.connect() as conn:
        transaction = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.mark.asyncio
async def test_a_report_row_accepts_a_forty_character_build_id(report_session: AsyncSession):
    report = SharedReport(
        id=uuid.uuid4(),
        token=str(uuid.uuid4()),
        simulation_type="quarter_car",
        params={},
        result={},
        software_version=COMMIT_ID,
        title="build id width",
        notes="",
    )
    report_session.add(report)
    await report_session.flush()

    assert report.software_version == COMMIT_ID
