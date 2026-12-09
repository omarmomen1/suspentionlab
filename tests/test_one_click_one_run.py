"""One user-asked quarter-car run bills one run, not two.

The quarter-car page posts the simulation and then, on the same click, fetches the validity
card (frontend/hooks/useQuarterCarSimulation.ts:136). The validity router was mounted with
inline_compute_guard, which meters one monthly simulation on entry, so that one click was
charged twice: once for the solve and once for the card describing it. solver_gate's
FREE_SOLVER_ROUTES already declared the route solver-free, and the guard never asked.
"""
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.core import compute_governance, redis_client
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token

PARAMS = {"m_s": 300.0, "k_s": 35000.0, "c": 2000.0, "m_u": 40.0, "k_t": 200000.0}
SIMULATE_PAYLOAD = {"params": PARAMS, "profile": {"profile_type": "step", "amplitude": 0.05}}
VALIDITY_PAYLOAD = {"model": "quarter_car", "params": PARAMS}


async def _pro_user_with_token():
    user_id = uuid.uuid4()
    email = f"oneclick-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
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
async def test_a_solve_and_its_validity_card_bill_one_run(monkeypatch):
    real_meter = compute_governance.meter_simulation
    charges = {"n": 0}

    async def counting_meter(*args, **kwargs):
        charges["n"] += 1
        return await real_meter(*args, **kwargs)

    # Production runs with Redis disabled (the deployed API reports
    # `redis: disabled_in_process` on /ready), which is the path where the inline guard bills a
    # run through the durable counter. Force that path so the test measures what production does.
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    # Every path that bills a run goes through this one function: the simulate route calls it
    # directly, and the inline guard reaches it through _meter_inline_solve.
    monkeypatch.setattr(compute_governance, "meter_simulation", counting_meter)

    _user_id, token = await _pro_user_with_token()
    headers = {"Authorization": f"Bearer {token}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        solve = await client.post("/api/v1/simulate", json=SIMULATE_PAYLOAD, headers=headers)
        assert solve.status_code in (200, 202), solve.text
        card = await client.post("/api/v1/models/validity", json=VALIDITY_PAYLOAD, headers=headers)
        assert card.status_code == 200, card.text

    assert charges["n"] == 1, (
        f"one click was billed {charges['n']} runs; the solve is the run, the validity card "
        "describes it"
    )


@pytest.mark.asyncio
async def test_the_validity_metadata_route_bills_nothing(monkeypatch):
    real_meter = compute_governance.meter_simulation
    charges = {"n": 0}

    async def counting_meter(*args, **kwargs):
        charges["n"] += 1
        return await real_meter(*args, **kwargs)

    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    monkeypatch.setattr(compute_governance, "meter_simulation", counting_meter)

    _user_id, token = await _pro_user_with_token()
    headers = {"Authorization": f"Bearer {token}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        meta = await client.get("/api/v1/models/validity/meta", headers=headers)
        assert meta.status_code == 200, meta.text
        assert meta.json()["bands"], "the route still has to return its metadata"

    assert charges["n"] == 0, (
        f"reading static metadata billed {charges['n']} runs; it computes nothing"
    )
