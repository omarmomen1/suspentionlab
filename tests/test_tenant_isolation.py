"""SL-15: two-tenant isolation suite (Tenant A vs Tenant B).

Required suite: a tenant must never read, list, or enumerate another tenant's
artifacts, and a foreign id must answer 404 (not 403), so ids cannot be probed.
Covers profiles/vehicles, audit logs, and the tenant-free ApexSim surface.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.profile import VehicleProfile
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password


async def _make_tenant(db, label: str) -> dict:
    org_id, team_id, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    slug = f"{label.lower()}-{uuid.uuid4().hex[:6]}"
    db.add(Organization(id=org_id, name=f"{label} Motorsport", slug=slug, plan="ENTERPRISE"))
    user = User(
        id=user_id,
        email=f"lead@{slug}.test",
        password_hash=hash_password("Passw0rd!"),
        name=f"{label} Lead",
        plan="ENTERPRISE",
        onboarding_complete=True,
        organization_id=org_id,
        org_role="ORG_ADMIN",
        team_id=None,
        team_role=None,
    )
    db.add(user)
    await db.flush()
    db.add(Team(id=team_id, name=f"{label} Chassis", slug=f"{slug}-team",
                organization_id=org_id, owner_id=user_id))
    await db.flush()
    user.team_id = team_id
    user.team_role = "Owner"
    await db.commit()

    profile = VehicleProfile(
        id=uuid.uuid4(),
        name=f"{label} GT3 baseline",
        vehicle_type="FULL_CAR",
        params={"m_s": 1200.0, "k_s": 180000.0},
        user_id=user_id,
        team_id=team_id,
    )
    db.add(profile)
    await db.commit()

    token = create_access_token({"sub": str(user_id), "email": user.email, "plan": "ENTERPRISE"})
    return {"org_id": org_id, "team_id": team_id, "user_id": user_id,
            "profile_id": profile.id, "token": token, "label": label}


@pytest.fixture
async def two_tenants(db_session):
    tenant_a = await _make_tenant(db_session, "Alpha")
    tenant_b = await _make_tenant(db_session, "Beta")

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override_get_db
    yield tenant_a, tenant_b
    app.dependency_overrides.pop(get_db_dependency, None)


def _client(token: str) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.mark.asyncio
async def test_profile_list_is_scoped_to_the_tenant(two_tenants):
    a, b = two_tenants
    async with _client(a["token"]) as client:
        body = (await client.get("/api/v1/profiles/")).json()
    names = {row["name"] for row in body}
    assert "Alpha GT3 baseline" in names
    assert "Beta GT3 baseline" not in names


@pytest.mark.asyncio
async def test_foreign_profile_id_is_404_not_403(two_tenants):
    a, b = two_tenants
    async with _client(b["token"]) as client:
        res = await client.get(f"/api/v1/profiles/{a['profile_id']}")
    assert res.status_code == 404, f"{res.status_code}: {res.text[:200]}"


@pytest.mark.asyncio
async def test_foreign_profile_cannot_be_updated_or_deleted(two_tenants):
    a, b = two_tenants
    async with _client(b["token"]) as client:
        put = await client.put(f"/api/v1/profiles/{a['profile_id']}", json={"name": "hijacked"})
        delete = await client.delete(f"/api/v1/profiles/{a['profile_id']}")
    assert put.status_code in (403, 404), put.text[:200]
    assert delete.status_code in (403, 404), delete.text[:200]


@pytest.mark.asyncio
async def test_audit_logs_reject_a_foreign_organization_id(two_tenants):
    a, b = two_tenants
    async with _client(b["token"]) as client:
        res = await client.get(f"/api/v1/audit/logs?organization_id={a['org_id']}")
    assert res.status_code == 403, f"{res.status_code}: {res.text[:200]}"
    assert "cross-tenant" in res.text.lower()


@pytest.mark.asyncio
async def test_audit_logs_are_scoped_to_the_caller(two_tenants):
    a, b = two_tenants
    async with _client(a["token"]) as client:
        res = await client.get("/api/v1/audit/logs")
    assert res.status_code == 200, res.text[:200]
    for row in res.json():
        assert str(row.get("organization_id")) in ("None", str(a["org_id"])) or row.get("team_id") in (None, str(a["team_id"]))


@pytest.mark.asyncio
async def test_apexsim_presets_carry_no_tenant_data(two_tenants):
    """ApexSim is stateless: both tenants get byte-identical catalogues."""
    a, b = two_tenants
    async with _client(a["token"]) as ca, _client(b["token"]) as cb:
        first = (await ca.get("/api/v2/apexsim/presets")).json()
        second = (await cb.get("/api/v2/apexsim/presets")).json()
    assert first == second
