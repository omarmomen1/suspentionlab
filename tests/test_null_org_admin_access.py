"""SL-06: an ORG_ADMIN whose organization and team are null must not 500.

Production shape: ``organizations`` / ``teams`` are deleted with ON DELETE SET
NULL, so a user keeps ``org_role = 'ORG_ADMIN'`` while ``organization_id`` and
``team_id`` are NULL. ``/garage`` and ``/api/v1/profiles`` used to answer 500
for that account.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password


@pytest.fixture
async def orphan_admin(db_session):
    user_id = uuid.uuid4()
    user = User(
        id=user_id,
        email=f"org-admin-no-tenant-{user_id.hex[:8]}@suspensionlab.test",
        password_hash=hash_password("Passw0rd!"),
        plan="ENTERPRISE",
        onboarding_complete=True,
        organization_id=None,
        org_role="ORG_ADMIN",
        team_id=None,
        team_role=None,
    )
    db_session.add(user)
    await db_session.commit()

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override_get_db
    token = create_access_token(
        {"sub": str(user_id), "email": user.email, "plan": "ENTERPRISE"}
    )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        yield client
    app.dependency_overrides.pop(get_db_dependency, None)


@pytest.mark.asyncio
async def test_profiles_list_returns_200_for_null_org_and_team(orphan_admin):
    res = await orphan_admin.get("/api/v1/profiles/")
    assert res.status_code == 200, res.text
    assert isinstance(res.json(), list)


@pytest.mark.asyncio
async def test_profile_create_returns_200_for_null_org_and_team(orphan_admin):
    res = await orphan_admin.post(
        "/api/v1/profiles/",
        json={
            "name": "Null tenant car",
            "vehicle_type": "QUARTER_CAR",
            "params": {"mass_sprung_kg": 300.0},
        },
    )
    assert res.status_code in (200, 201), res.text
    assert res.json()["team_id"] is None


@pytest.mark.asyncio
async def test_auth_me_returns_200_for_null_org_and_team(orphan_admin):
    res = await orphan_admin.get("/api/v1/auth/me")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body.get("organization_id") is None
    assert body.get("team_id") is None
    assert body.get("org_role") == "ORG_ADMIN"


@pytest.mark.asyncio
async def test_garage_facing_endpoints_never_500_for_null_tenant_admin(orphan_admin):
    """Every endpoint the /garage page calls must answer, never 500."""
    for path in ("/api/v1/profiles/", "/api/v1/organizations/current", "/api/v1/teams/current"):
        res = await orphan_admin.get(path)
        assert res.status_code < 500, f"{path} -> {res.status_code}: {res.text[:300]}"
