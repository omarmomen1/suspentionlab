"""
tests/test_organization_plan_trust_boundary.py
==============================================
Plan / tier / entitlement fields on the organization and team write routes are
server-owned. A client may name its organization and its policy settings; it may
not name its own paid tier.

What this file pins:

1. POST /organizations with ``plan`` (or ``tier``/``entitlements``/``seats``/
   ``quota``/``billing_status``) in the body is refused with 422 and persists
   nothing: no organization row, no membership, no elevated effective plan.
2. POST /organizations/{org_id}/teams with ``plan`` is refused with 422 and
   creates no team.
3. POST /teams (the standalone Team Pass route) refuses a ``plan`` in the body
   instead of silently ignoring it.
4. PATCH /organizations/{org_id} refuses ``plan``/``billing_status`` rather than
   silently dropping them, and leaves the stored plan untouched.
5. A normal creation with just a name and a slug succeeds and receives only the
   server-derived default tier (the creator's own verified tier).
6. The server-side provisioning path (license activation) still upgrades an
   organization to ENTERPRISE.

Run:  python -m pytest tests/test_organization_plan_trust_boundary.py -x -q
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from suspensionlab.backend.api.main import app
from suspensionlab.backend.api.routes.gumroad_routes import _apply_license_upgrade
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import UserContext
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password
from suspensionlab.shared.models import PlanTier

API = "/api/v1"


# ── helpers ───────────────────────────────────────────────────────────────────

async def _make_user(plan: str = "FREE") -> tuple[uuid.UUID, str]:
    user_id = uuid.uuid4()
    email = f"boundary-{uuid.uuid4().hex[:10]}@example.com"
    async with SessionLocal() as db:
        db.add(
            User(
                id=user_id,
                email=email,
                password_hash=hash_password("Str0ngPass!23"),
                name="Trust Boundary",
                plan=plan,
                onboarding_complete=True,
            )
        )
        await db.commit()
    return user_id, email


def _token(user_id, email, plan: str = "FREE") -> str:
    return create_access_token({"sub": str(user_id), "email": email, "plan": plan})


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _org_by_slug(slug: str) -> Organization | None:
    async with SessionLocal() as db:
        return (
            await db.execute(select(Organization).where(Organization.slug == slug))
        ).scalar_one_or_none()


async def _org_by_id(org_id) -> Organization | None:
    async with SessionLocal() as db:
        return (
            await db.execute(select(Organization).where(Organization.id == org_id))
        ).scalar_one_or_none()


async def _user_row(user_id) -> User:
    async with SessionLocal() as db:
        return (await db.execute(select(User).where(User.id == user_id))).scalar_one()


async def _team_rows(org_id) -> list[Team]:
    async with SessionLocal() as db:
        res = await db.execute(select(Team).where(Team.organization_id == org_id))
        return list(res.scalars().all())


async def _make_org_admin(token: str) -> tuple[str, str]:
    """Create an organization the honest way and return (org_id, slug)."""
    slug = f"boundary-org-{uuid.uuid4().hex[:8]}"
    async with _client() as client:
        res = await client.post(
            f"{API}/organizations",
            json={"name": "Boundary Workspace", "slug": slug},
            headers=_auth(token),
        )
    assert res.status_code == 201, f"setup: honest org create returned {res.status_code}: {res.text}"
    return res.json()["id"], slug


# ── 1. organization create: forged plan / entitlement fields ──────────────────

@pytest.mark.asyncio
async def test_forged_plan_on_organization_create_is_rejected():
    user_id, email = await _make_user(plan="FREE")
    token = _token(user_id, email, "FREE")
    slug = f"forged-org-{uuid.uuid4().hex[:8]}"

    async with _client() as client:
        res = await client.post(
            f"{API}/organizations",
            json={"name": "Forged Enterprise Org", "slug": slug, "plan": "ENTERPRISE"},
            headers=_auth(token),
        )
        me = await client.get(f"{API}/auth/me", headers=_auth(token))

    print(f"[fail-before evidence] POST /organizations plan=ENTERPRISE -> {res.status_code} {res.text[:300]}")

    org = await _org_by_slug(slug)
    user = await _user_row(user_id)
    me_plan = me.json().get("plan")

    assert res.status_code in (400, 422), (
        f"forged plan accepted: {res.status_code} {res.text[:400]}; "
        f"org row plan={getattr(org, 'plan', None)!r}"
    )
    assert org is None, f"forged organization persisted with plan={org.plan!r}"
    assert user.organization_id is None, "forged organization was assigned to the caller"
    assert me_plan != PlanTier.ENTERPRISE.value, f"caller's effective plan became {me_plan!r}"


@pytest.mark.asyncio
async def test_forged_entitlement_fields_on_organization_create_are_rejected():
    user_id, email = await _make_user(plan="FREE")
    token = _token(user_id, email, "FREE")

    forged_fields = {
        "tier": "ENTERPRISE",
        "entitlements": ["cae_export", "audit_ledger"],
        "seats": 500,
        "quota": 999999,
        "billing_status": "active",
    }

    async with _client() as client:
        for field, value in forged_fields.items():
            slug = f"forged-{field}-{uuid.uuid4().hex[:8]}"
            body = {"name": f"Forged {field}", "slug": slug, field: value}
            res = await client.post(f"{API}/organizations", json=body, headers=_auth(token))
            print(f"[fail-before evidence] POST /organizations {field}={value!r} -> {res.status_code} {res.text[:200]}")
            org = await _org_by_slug(slug)
            assert res.status_code in (400, 422), (
                f"unknown privilege field {field!r} accepted: {res.status_code} {res.text[:300]}"
            )
            assert org is None, f"organization persisted for unknown privilege field {field!r}"


# ── 2. organization team create: forged plan ─────────────────────────────────

@pytest.mark.asyncio
async def test_forged_plan_on_organization_team_create_is_rejected():
    user_id, email = await _make_user(plan="FREE")
    token = _token(user_id, email, "FREE")
    org_id, _slug = await _make_org_admin(token)

    async with _client() as client:
        res = await client.post(
            f"{API}/organizations/{org_id}/teams",
            json={"name": "Forged Team", "slug": f"forged-team-{uuid.uuid4().hex[:8]}", "plan": "ENTERPRISE"},
            headers=_auth(token),
        )
    print(f"[fail-before evidence] POST /organizations/{{id}}/teams plan=ENTERPRISE -> {res.status_code} {res.text[:300]}")

    teams = await _team_rows(uuid.UUID(org_id))
    assert res.status_code in (400, 422), (
        f"forged team plan accepted: {res.status_code} {res.text[:300]}; "
        f"teams={[(str(t.id), t.plan) for t in teams]}"
    )
    assert not [t for t in teams if t.plan == PlanTier.ENTERPRISE.value], (
        f"a team persisted with ENTERPRISE plan: {[(str(t.id), t.plan) for t in teams]}"
    )


# ── 3. standalone team create: forged plan is rejected, not ignored ──────────

@pytest.mark.asyncio
async def test_forged_plan_on_standalone_team_create_is_rejected():
    user_id, email = await _make_user(plan="PRO")
    token = _token(user_id, email, "PRO")

    async with _client() as client:
        res = await client.post(
            f"{API}/teams/",
            json={"name": f"Forged Solo Team {uuid.uuid4().hex[:6]}", "plan": "ENTERPRISE"},
            headers=_auth(token),
        )
    print(f"[fail-before evidence] POST /teams plan=ENTERPRISE -> {res.status_code} {res.text[:300]}")

    user = await _user_row(user_id)
    assert res.status_code in (400, 422), f"forged plan on team create returned {res.status_code}: {res.text[:300]}"
    assert user.team_id is None, "a team was created from a forged payload"


# ── 4. organization PATCH: forged plan is rejected, stored plan unchanged ────

@pytest.mark.asyncio
async def test_forged_plan_on_organization_patch_is_rejected():
    user_id, email = await _make_user(plan="FREE")
    token = _token(user_id, email, "FREE")
    org_id, _slug = await _make_org_admin(token)
    before = await _org_by_id(uuid.UUID(org_id))

    async with _client() as client:
        for field, value in (("plan", "ENTERPRISE"), ("billing_status", "active"), ("entitlements", ["cae_export"])):
            res = await client.patch(
                f"{API}/organizations/{org_id}",
                json={field: value},
                headers=_auth(token),
            )
            print(f"[fail-before evidence] PATCH /organizations/{{id}} {field}={value!r} -> {res.status_code} {res.text[:200]}")
            assert res.status_code in (400, 422), (
                f"PATCH accepted unknown privilege field {field!r}: {res.status_code} {res.text[:300]}"
            )

    after = await _org_by_id(uuid.UUID(org_id))
    assert after.plan == before.plan, f"stored plan changed {before.plan!r} -> {after.plan!r}"
    assert after.subscription_status == before.subscription_status


# ── 5. honest creation gets only the server-derived default ──────────────────

@pytest.mark.asyncio
async def test_honest_organization_create_gets_server_derived_default():
    user_id, email = await _make_user(plan="FREE")
    token = _token(user_id, email, "FREE")
    slug = f"honest-org-{uuid.uuid4().hex[:8]}"

    async with _client() as client:
        res = await client.post(
            f"{API}/organizations",
            json={"name": "Honest Workspace", "slug": slug},
            headers=_auth(token),
        )
        me = await client.get(f"{API}/auth/me", headers=_auth(token))

    assert res.status_code == 201, f"honest create failed: {res.status_code} {res.text[:300]}"
    org = await _org_by_slug(slug)
    assert org is not None
    # A FREE creator's organization starts FREE: the tier is derived from the
    # creator's verified plan, never from the request body.
    assert org.plan == PlanTier.FREE.value, f"FREE creator's org started on {org.plan!r}"
    assert res.json()["plan"] == PlanTier.FREE.value
    assert me.json()["plan"] == PlanTier.FREE.value


@pytest.mark.asyncio
async def test_honest_organization_create_keeps_a_paying_creators_tier():
    user_id, email = await _make_user(plan=PlanTier.ENTERPRISE.value)
    token = _token(user_id, email, PlanTier.ENTERPRISE.value)
    slug = f"enterprise-org-{uuid.uuid4().hex[:8]}"

    async with _client() as client:
        res = await client.post(
            f"{API}/organizations",
            json={"name": "Paid Workspace", "slug": slug},
            headers=_auth(token),
        )

    assert res.status_code == 201, f"paid creator's org create failed: {res.status_code} {res.text[:300]}"
    org = await _org_by_slug(slug)
    assert org.plan == PlanTier.ENTERPRISE.value, f"paid creator's org started on {org.plan!r}"


# ── 6. server-side provisioning still upgrades the organization ──────────────

@pytest.mark.asyncio
async def test_server_provisioning_path_still_upgrades_organization():
    user_id, email = await _make_user(plan="FREE")
    token = _token(user_id, email, "FREE")
    org_id, _slug = await _make_org_admin(token)

    user_ctx = UserContext(user_id=str(user_id), plan="FREE", email=email, name="Trust Boundary")
    license_key = f"SLPRO-ENT-test-{uuid.uuid4().hex}"

    async with SessionLocal() as db:
        result = await _apply_license_upgrade(
            db=db,
            user_data=user_ctx,
            target_plan=PlanTier.ENTERPRISE,
            license_key=license_key,
            seats=3,
        )
    assert result.success is True

    org = await _org_by_id(uuid.UUID(org_id))
    assert org.plan == PlanTier.ENTERPRISE.value, f"provisioning left the org on {org.plan!r}"
    assert org.subscription_status == "active"

    async with _client() as client:
        me = await client.get(f"{API}/auth/me", headers=_auth(token))
    assert me.json()["plan"] == PlanTier.ENTERPRISE.value
