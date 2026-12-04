"""The Phase 3K.1 engineering question must carry the author it was given.

Commit 040a93d started passing ``author="benchmark run"`` into
``Phase3K1CaseService.create_engineering_question`` while the method still took
no such argument, so ``execute_end_to_end_case`` raised TypeError before it
reached validation and the 3K.1 benchmark could not run at all. Nothing noticed,
because the tests that walk that path skip in a clean clone when the external
dataset is absent (tests/test_phase3k1_end_to_end_case.py, artifact gate
``external_dataset``).

These tests exercise the same call without the dataset. The method itself reads
no telemetry: it writes a question row from constants and the context it is
given, so the author contract can be pinned without the CSV. If the argument is
dropped from the signature, or dropped from the call site, one of these fails.
"""

from __future__ import annotations

import inspect
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.engineering_question import EngineeringQuestion
from suspensionlab.backend.services.phase3k1_case_service import Phase3K1CaseService


@pytest.fixture
async def async_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


def test_create_engineering_question_accepts_an_author():
    """The argument the end-to-end case passes must exist on the method."""
    params = inspect.signature(Phase3K1CaseService.create_engineering_question).parameters
    assert "author" in params, (
        "create_engineering_question no longer accepts author, but "
        "execute_end_to_end_case passes it: the 3K.1 benchmark will raise TypeError "
        "before validation again."
    )


def test_end_to_end_call_site_passes_an_author():
    """The call inside execute_end_to_end_case must name who asked."""
    source = inspect.getsource(Phase3K1CaseService.execute_end_to_end_case)
    assert "create_engineering_question(" in source
    call_line = next(
        line for line in source.splitlines() if "create_engineering_question(" in line
    )
    assert "author=" in call_line, (
        "execute_end_to_end_case no longer passes author into "
        f"create_engineering_question: {call_line.strip()}"
    )


async def test_question_persists_the_author_it_was_given(async_db: AsyncSession):
    """The row must record the caller's attribution, not a placeholder."""
    user_id = str(uuid.uuid4())
    await Phase3K1CaseService.create_engineering_question(
        db=async_db,
        user_id=user_id,
        team_id=None,
        investigation_code="INV-P3K1-01",
        question_id="Q-P3K1-01",
        author="benchmark run",
    )

    rows = (await async_db.execute(select(EngineeringQuestion))).scalars().all()
    assert len(rows) == 1
    assert rows[0].created_by == "benchmark run"
    assert rows[0].question_id == "Q-P3K1-01"


async def test_question_refuses_to_invent_an_author(async_db: AsyncSession):
    """A question with no author is a fabricated record, so it must not be written."""
    with pytest.raises(ValueError, match="author is required"):
        await Phase3K1CaseService.create_engineering_question(
            db=async_db,
            user_id=str(uuid.uuid4()),
            team_id=None,
            author=None,
        )

    rows = (await async_db.execute(select(EngineeringQuestion))).scalars().all()
    assert rows == []
