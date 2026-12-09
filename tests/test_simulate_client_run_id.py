"""A client that lost the answer to a run is given that run, not a second one.

J13: the route charged the meter and then ran the solve under a ceiling. When the ceiling
fired the caller got an error while the job row existed and the meter had already moved -
an error for work that was done and paid for. The fix is the client's own run id: a retry
carrying an id the server already has is answered with that job and never reaches the
meter, and a ceiling that fires after the job exists is answered with the job rather than
with the error.
"""
import asyncio
import uuid

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from suspensionlab.backend.api.main import app
from suspensionlab.backend.api.routes.simulate import quarter_car as quarter_car_route
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token

PAYLOAD = {
    "params": {"m_s": 300.0, "k_s": 35000.0, "c": 2000.0, "m_u": 40.0, "k_t": 200000.0},
    "profile": {"profile_type": "step", "amplitude": 0.05},
}


async def _pro_user_with_token():
    user_id = uuid.uuid4()
    email = f"j13-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
    org_id = uuid.uuid4()
    team_id = uuid.uuid4()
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
                plan="PRO",
            )
        )
        await db.commit()
    token = create_access_token(
        {
            "sub": str(user_id),
            "user_id": str(user_id),
            "email": email,
            "role": "ENGINEER",
            "plan": "PRO",
            "organization_id": str(org_id),
            "team_id": str(team_id),
        }
    )
    return str(user_id), token


@pytest.mark.asyncio
async def test_a_retry_with_the_same_client_run_id_gets_the_same_job_and_one_charge(monkeypatch):
    from suspensionlab.backend.core import compute_governance

    # Count the charges instead of reading the counter: the counter's storage is not what
    # this test is about, and a retry that never reaches the meter cannot have charged.
    real_meter = compute_governance.meter_simulation
    charges = {"n": 0}

    async def counting_meter(*args, **kwargs):
        charges["n"] += 1
        return await real_meter(*args, **kwargs)

    monkeypatch.setattr(compute_governance, "meter_simulation", counting_meter)

    user_id, token = await _pro_user_with_token()
    client_run_id = f"run-{uuid.uuid4().hex[:8]}"
    body = dict(PAYLOAD, client_run_id=client_run_id)
    headers = {"Authorization": f"Bearer {token}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.post("/api/v1/simulate", json=body, headers=headers)
        assert first.status_code in (200, 202), first.text
        second = await client.post("/api/v1/simulate", json=body, headers=headers)
        assert second.status_code in (200, 202), second.text

    assert second.json()["job_id"] == first.json()["job_id"], (
        "a retry that carries the id of a run that exists must be answered with that run"
    )

    async with SessionLocal() as db:
        jobs = (
            await db.execute(select(JobRecord).where(JobRecord.user_id == uuid.UUID(user_id)))
        ).scalars().all()

    assert len(jobs) == 1, f"the retry created a second job: {[str(j.id) for j in jobs]}"
    assert charges["n"] == 1, f"the retry was charged again: {charges['n']} charges for one run"


@pytest.mark.asyncio
async def test_a_ceiling_that_fires_after_the_job_exists_answers_with_the_job(monkeypatch):
    user_id, token = await _pro_user_with_token()
    client_run_id = f"run-{uuid.uuid4().hex[:8]}"

    async def ceiling_fires_after_the_row_exists(family, coro):
        # The service creates and commits the job row before it runs anything, so by the
        # time a real ceiling fires the row is already there. Behave the same way: let the
        # call run far enough to create the row, then give up on it.
        task = asyncio.create_task(coro)
        await asyncio.sleep(0.2)
        task.cancel()
        raise HTTPException(status_code=504, detail="Simulation exceeded its time ceiling.")

    monkeypatch.setattr(quarter_car_route, "run_with_timeout", ceiling_fires_after_the_row_exists)

    body = dict(PAYLOAD, client_run_id=client_run_id)
    headers = {"Authorization": f"Bearer {token}"}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/v1/simulate", json=body, headers=headers)

    assert res.status_code == 202, (
        f"the caller was told the run failed while the job existed: {res.status_code} {res.text}"
    )
    answered_job_id = res.json()["job_id"]

    async with SessionLocal() as db:
        row = (
            await db.execute(
                select(JobRecord).where(JobRecord.client_run_id == client_run_id)
            )
        ).scalars().first()

    assert row is not None, "no job was created, so this test proves nothing"
    assert str(row.id) == answered_job_id, (
        "the answer must name the job the run actually produced"
    )
