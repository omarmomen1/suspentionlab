"""A route declared free leaves monthly usage unchanged, keeps auth, and keeps the cap.

/models/validity runs no solver and FREE_SOLVER_ROUTES says so, but it was mounted with
inline_compute_guard, which meters one monthly simulation on entry. The route-coverage test
checked the free-list entry and the absence of solver_gate, never the router-level guard and
never the counter, so it passed while a paying customer was billed a run per page load.

The guard at that mount also enforces the per-plan inline concurrency cap, so removing it
outright would uncap the route. These tests pin all three halves: no charge, still
authenticated, still capped.
"""
import uuid
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.core import compute_governance, redis_client
from suspensionlab.backend.core.inline_leases import inline_lease
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token

PARAMS = {"m_s": 300.0, "k_s": 35000.0, "c": 2000.0, "m_u": 40.0, "k_t": 200000.0}
VALIDITY_PAYLOAD = {"model": "quarter_car", "params": PARAMS}


async def _user_with_token(plan: str):
    user_id = uuid.uuid4()
    email = f"freeroute-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
    org_id = uuid.uuid4()
    team_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(
            User(
                id=user_id, email=email, password_hash="test_pw_hash",
                organization_id=org_id, team_id=team_id, org_role="MEMBER",
                team_role="ENGINEER", plan=plan,
            )
        )
        await db.commit()
    token = create_access_token(
        {
            "sub": str(user_id), "user_id": str(user_id), "email": email,
            "role": "ENGINEER", "plan": plan,
            "organization_id": str(org_id), "team_id": str(team_id),
        }
    )
    return str(user_id), token


@pytest.fixture(autouse=True)
def _production_path(monkeypatch):
    # Production reports `redis: disabled_in_process` on /ready: the durable-counter path.
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", [("post", "/api/v1/models/validity"), ("get", "/api/v1/models/validity/meta")])
async def test_a_free_route_leaves_monthly_usage_unchanged(method, path):
    user_id, token = await _user_with_token("PRO")
    headers = {"Authorization": f"Bearer {token}"}
    before = await compute_governance.get_monthly_usage(user_id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        kwargs = {"json": VALIDITY_PAYLOAD} if method == "post" else {}
        for _ in range(3):
            resp = await getattr(client, method)(path, headers=headers, **kwargs)
            assert resp.status_code == 200, resp.text

    after = await compute_governance.get_monthly_usage(user_id)
    assert after == before, f"three free requests moved monthly usage {before} -> {after}"


@pytest.mark.asyncio
async def test_a_free_route_still_requires_authentication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/api/v1/models/validity", json=VALIDITY_PAYLOAD)
    assert resp.status_code in (401, 403), resp.text


@pytest.mark.asyncio
async def test_a_free_route_is_still_held_to_the_plan_concurrency_cap():
    """FREE allows 1 inline slot. With that slot held, the free route must refuse (429)."""
    user_id, token = await _user_with_token("FREE")
    headers = {"Authorization": f"Bearer {token}"}
    holder = SimpleNamespace(user_id=user_id, plan="FREE")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        async with inline_lease(user=holder, route="/test-holder"):
            held = await client.post("/api/v1/models/validity", json=VALIDITY_PAYLOAD, headers=headers)
        released = await client.post("/api/v1/models/validity", json=VALIDITY_PAYLOAD, headers=headers)

    assert held.status_code == 429, f"cap not enforced on the free route: {held.status_code} {held.text}"
    assert released.status_code == 200, "the slot must free again once the holder finishes"
    assert await compute_governance.get_monthly_usage(user_id) == 0, "a refused or served free request must not bill"


@pytest.mark.asyncio
async def test_a_solving_route_is_still_metered():
    """The other half: the charge was moved off the free route, not off the metered ones."""
    user_id, token = await _user_with_token("PRO")
    headers = {"Authorization": f"Bearer {token}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/simulate",
            json={"params": PARAMS, "profile": {"profile_type": "step", "amplitude": 0.05}},
            headers=headers,
        )
        assert resp.status_code in (200, 202), resp.text
    assert await compute_governance.get_monthly_usage(user_id) == 1
