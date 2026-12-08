"""A refused run must not spend a monthly unit.

meter_simulation increments the durable counter, then compares it to the quota, then raises
402. The increment is committed on its own, so the refusal used to return with the unit spent.
Measured on the live API: five clicks that were all refused moved the account's counter from
506 to 511 against a ceiling of 500, so a user pressing the button in good faith dug themselves
further past the limit with every press.
"""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from suspensionlab.backend.core import compute_governance as cg
from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database.models.usage_counter import UsageCounter


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


async def _count(db, uid) -> int:
    row = (
        await db.execute(
            select(UsageCounter).where(
                UsageCounter.user_id == uid, UsageCounter.month == cg._month_key()
            )
        )
    ).scalar_one_or_none()
    return 0 if row is None else int(row.count or 0)


@pytest.mark.asyncio
async def test_a_refused_run_does_not_spend_a_unit(db, monkeypatch):
    # Production has no Redis (/ready reports disabled_in_process), so the durable counter is
    # the path a refused click actually takes.
    monkeypatch.setattr(
        "suspensionlab.backend.core.redis_client.get_async_redis_conn", lambda: None
    )

    uid = uuid.uuid4()
    quota = cg.SIM_QUOTAS["FREE"]
    db.add(UsageCounter(user_id=uid, month=cg._month_key(), count=quota))
    await db.commit()

    with pytest.raises(Exception) as refused:
        await cg.meter_simulation(db, str(uid), "FREE")

    assert "402" in str(refused.value) or getattr(refused.value, "status_code", None) == 402
    assert await _count(db, uid) == quota, "a refused run must not spend a unit"
