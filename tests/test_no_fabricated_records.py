"""A fresh account must see empty results, never invented records."""
import uuid
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database import models  # noqa: F401  registers tables
from suspensionlab.backend.services.timeline_decision_service import TimelineDecisionService
from suspensionlab.backend.services.engineering_question_service import EngineeringQuestionService


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_fresh_user_timeline_is_empty(db):
    uid, tid = str(uuid.uuid4()), str(uuid.uuid4())
    assert await TimelineDecisionService.list_timeline_events(db, uid, tid) == []
    # a second read must not have inserted anything
    assert await TimelineDecisionService.list_timeline_events(db, uid, tid) == []


@pytest.mark.asyncio
async def test_fresh_user_questions_are_empty(db):
    uid = str(uuid.uuid4())
    assert await EngineeringQuestionService.list_questions(db, uid) == []
    assert await EngineeringQuestionService.list_questions(db, uid) == []


@pytest.mark.asyncio
async def test_baseline_question_ids_are_not_resolved_for_fresh_user(db):
    uid = str(uuid.uuid4())
    for qid in ("q-damper-t9", "q-tire-sat-t7", "q-aero-balance"):
        with pytest.raises(LookupError):
            await EngineeringQuestionService.get_question(db, qid, uid)
