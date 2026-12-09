"""A request refused for being over quota does not spend the run it refuses.

meter_simulation recorded the run first and compared the total to the quota second, so a
request refused with 402 had already incremented the counter: the message said "quota reached
(50/50)" while the counter read 51, and the next month started from the wrong number. The
check now happens under the same row lock as the write (and the Redis increment is given back),
so a refusal leaves the counter where it was.
"""
import uuid

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from suspensionlab.backend.api.main import app
from suspensionlab.backend.core import compute_governance, redis_client
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.usage_counter import UsageCounter
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token

FREE_QUOTA = compute_governance.SIM_QUOTAS["FREE"]
PARAMS = {"m_s": 300.0, "k_s": 35000.0, "c": 2000.0, "m_u": 40.0, "k_t": 200000.0}


async def _free_user(used: int):
    user_id = uuid.uuid4()
    email = f"quota402-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
    org_id, team_id = uuid.uuid4(), uuid.uuid4()
    async with SessionLocal() as db:
        db.add(
            User(
                id=user_id,
                email=email,
                password_hash="test_pw_hash",
                organization_id=org_id,
                team_id=team_id,
                org_role="MEMBER",
                team_role="ENGINEER",
                plan="FREE",
            )
        )
        db.add(
            UsageCounter(
                user_id=user_id,
                month=compute_governance._month_key(),
                count=used,
            )
        )
        await db.commit()
    return user_id, email, org_id, team_id


async def _count(user_id) -> int:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                select(UsageCounter).where(
                    UsageCounter.user_id == user_id,
                    UsageCounter.month == compute_governance._month_key(),
                )
            )
        ).scalar_one()
        return int(row.count or 0)


@pytest.mark.asyncio
async def test_a_refusal_at_the_limit_leaves_the_counter_alone(monkeypatch):
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    user_id, _email, _o, _t = await _free_user(FREE_QUOTA)

    async with SessionLocal() as db:
        with pytest.raises(HTTPException) as refused:
            await compute_governance.meter_simulation(db, str(user_id), "FREE")

    assert refused.value.status_code == 402
    assert await _count(user_id) == FREE_QUOTA, (
        f"a refused run left the counter at {await _count(user_id)}; the message says "
        f"{FREE_QUOTA}/{FREE_QUOTA}"
    )


@pytest.mark.asyncio
async def test_the_last_run_inside_the_quota_is_still_granted(monkeypatch):
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    user_id, _email, _o, _t = await _free_user(FREE_QUOTA - 1)

    async with SessionLocal() as db:
        used = await compute_governance.meter_simulation(db, str(user_id), "FREE")

    assert used == FREE_QUOTA
    assert await _count(user_id) == FREE_QUOTA


@pytest.mark.asyncio
async def test_a_refused_simulation_through_the_app_does_not_charge(monkeypatch):
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    user_id, email, org_id, team_id = await _free_user(FREE_QUOTA)
    token = create_access_token(
        {
            "sub": str(user_id),
            "user_id": str(user_id),
            "email": email,
            "role": "ENGINEER",
            "plan": "FREE",
            "organization_id": str(org_id),
            "team_id": str(team_id),
        }
    )
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/simulate",
            json={"params": PARAMS, "profile": {"profile_type": "step", "amplitude": 0.05}},
            headers=headers,
        )

    assert resp.status_code == 402, resp.text
    assert await _count(user_id) == FREE_QUOTA, (
        "the user was refused for being at the quota and the refusal itself spent a run"
    )
