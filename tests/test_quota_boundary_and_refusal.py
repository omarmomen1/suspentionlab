"""The month's allowance, at the boundary.

Two defects, one cause. The counter was incremented before the cap was checked, so
a refusal happened at quota + 1 and the refused attempt stayed counted: pressing the
button again pushed the reader further past a ceiling they had already hit. And the
sentence printed the quota twice - "500/500" - whatever the counter said, so the
number a person could act on was not the number they had reached.

These tests sit at the boundary rather than in the middle, because the middle was
never the problem: a user one run short still gets that run, a user at the cap is
refused, and a refusal leaves the count exactly where it was.
"""
from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from suspensionlab.backend.core.compute_governance import (
    SIM_QUOTAS,
    _month_key,
    get_monthly_usage,
    meter_simulation,
)
from suspensionlab.backend.database.models.usage_counter import UsageCounter

PLAN = "FREE"
QUOTA = SIM_QUOTAS[PLAN]


def _no_redis():
    """Production runs with Redis disabled in process; the DB path is the one that enforces."""
    return patch(
        "suspensionlab.backend.core.redis_client.get_async_redis_conn", return_value=None
    )


async def _seed(db_session, uid: uuid.UUID, count: int) -> None:
    db_session.add(UsageCounter(user_id=uid, month=_month_key(), count=count))
    await db_session.commit()


async def _count(db_session, uid: uuid.UUID) -> int:
    with _no_redis():
        return await get_monthly_usage(str(uid), db=db_session)


@pytest.mark.asyncio
async def test_one_run_short_gets_that_run_and_lands_exactly_on_the_quota(db_session):
    uid = uuid.uuid4()
    await _seed(db_session, uid, QUOTA - 1)

    with _no_redis():
        used = await meter_simulation(db_session, str(uid), PLAN)

    assert used == QUOTA
    assert await _count(db_session, uid) == QUOTA


@pytest.mark.asyncio
async def test_at_the_quota_the_run_is_refused_and_the_count_does_not_move(db_session):
    uid = uuid.uuid4()
    await _seed(db_session, uid, QUOTA)

    with _no_redis():
        with pytest.raises(HTTPException) as refused:
            await meter_simulation(db_session, str(uid), PLAN)

    assert refused.value.status_code == 402
    assert await _count(db_session, uid) == QUOTA


@pytest.mark.asyncio
async def test_five_refused_attempts_leave_the_counter_identical(db_session):
    uid = uuid.uuid4()
    await _seed(db_session, uid, QUOTA)

    with _no_redis():
        for _ in range(5):
            with pytest.raises(HTTPException):
                await meter_simulation(db_session, str(uid), PLAN)

    assert await _count(db_session, uid) == QUOTA


@pytest.mark.asyncio
async def test_the_sentence_carries_the_real_numbers(db_session):
    uid = uuid.uuid4()
    await _seed(db_session, uid, QUOTA)

    with _no_redis():
        with pytest.raises(HTTPException) as refused:
            await meter_simulation(db_session, str(uid), PLAN)

    detail = refused.value.detail
    assert f"({QUOTA}/{QUOTA} on the {PLAN} plan" in detail
    assert _month_key() in detail


@pytest.mark.asyncio
async def test_a_counter_already_past_the_cap_reports_where_it_really_is(db_session):
    """A count inflated by earlier refused attempts must not be reported as the quota."""
    uid = uuid.uuid4()
    await _seed(db_session, uid, QUOTA + 3)

    with _no_redis():
        with pytest.raises(HTTPException) as refused:
            await meter_simulation(db_session, str(uid), PLAN)

    detail = refused.value.detail
    assert f"({QUOTA + 3}/{QUOTA} on the {PLAN} plan" in detail
    assert await _count(db_session, uid) == QUOTA + 3
