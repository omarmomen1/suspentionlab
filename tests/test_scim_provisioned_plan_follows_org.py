"""
tests/test_scim_provisioned_plan_follows_org.py
===============================================
A user provisioned through SCIM must get the organization's stored tier, not a
constant.

scim_routes.create_user hard-coded plan="PRO", so every provisioned account was
created on the paid Pro tier regardless of what its organization had paid for,
and auth._effective_user_plan then reported PRO for that user on every request.

Run:  python -m pytest tests/test_scim_provisioned_plan_follows_org.py -q
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import hash_password


async def _provision(org_plan: str) -> User:
    token = "scimtok-" + uuid.uuid4().hex
    org_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(Organization(
            id=org_id,
            name="SCIM Org",
            slug=f"scim-{uuid.uuid4().hex[:8]}",
            plan=org_plan,
            scim_enabled=True,
            scim_token_prefix=token[:12],
            scim_token_hash=hash_password(token),
        ))
        await db.commit()

    email = f"provisioned-{uuid.uuid4().hex[:8]}@example.com"
    body = {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
        "userName": email,
        "name": {"givenName": "Provisioned", "familyName": "Engineer"},
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/v1/scim/v2/Users",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
    print(f"[evidence] SCIM provision into a {org_plan} organization -> {res.status_code} {res.text[:200]}")
    assert res.status_code in (200, 201), res.text

    async with SessionLocal() as db:
        return (await db.execute(select(User).where(User.email == email))).scalar_one()


@pytest.mark.asyncio
async def test_scim_provisioned_user_in_a_free_org_is_not_pro():
    user = await _provision("FREE")
    assert user.plan == "FREE", f"a user provisioned into a FREE organization got {user.plan!r}"


@pytest.mark.asyncio
async def test_scim_provisioned_user_in_a_paid_org_keeps_the_org_tier():
    user = await _provision("ENTERPRISE")
    assert user.plan == "ENTERPRISE", f"a user provisioned into an ENTERPRISE organization got {user.plan!r}"
