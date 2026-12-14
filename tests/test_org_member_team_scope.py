"""
tests/test_org_member_team_scope.py
===================================
Adding a member to an organization must only be able to name a team that
belongs to that same organization.

Why: team membership is what team-scoped queries read, and
``auth._effective_user_plan`` takes the highest of the user's own plan, their
team's plan and their organization's plan. An ORG_ADMIN who could name any team
id could therefore add themselves to a team inside another tenant: their
effective plan jumped to that team's paid tier (ENTERPRISE) and their team_id
pointed into another customer's data.

Run:  python -m pytest tests/test_org_member_team_scope.py -q
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password

API = "/api/v1"


@pytest.mark.asyncio
async def test_member_cannot_be_put_in_a_team_from_another_organization():
    # The other tenant: a paying organization with a team.
    foreign_org_id, foreign_team_id, foreign_owner_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with SessionLocal() as db:
        db.add(Organization(id=foreign_org_id, name="Paying OEM", slug=f"paying-{uuid.uuid4().hex[:6]}", plan="ENTERPRISE"))
        db.add(User(
            id=foreign_owner_id,
            email=f"owner-{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("Str0ngPass!23"),
            name="Owner",
            plan="ENTERPRISE",
            organization_id=foreign_org_id,
            org_role="ORG_ADMIN",
            onboarding_complete=True,
        ))
        await db.commit()
        db.add(Team(
            id=foreign_team_id,
            name="Paying Team",
            slug=f"paying-team-{uuid.uuid4().hex[:6]}",
            owner_id=foreign_owner_id,
            plan="ENTERPRISE",
            organization_id=foreign_org_id,
        ))
        await db.commit()

    # The caller: a FREE user who administers their own FREE organization. The
    # organization row is written directly so this test does not depend on how
    # the create route derives its tier.
    caller_id = uuid.uuid4()
    caller_email = f"caller-{uuid.uuid4().hex[:8]}@example.com"
    own_org_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(Organization(id=own_org_id, name="Own Free Org", slug=f"own-{uuid.uuid4().hex[:8]}", plan="FREE"))
        db.add(User(
            id=caller_id,
            email=caller_email,
            password_hash=hash_password("Str0ngPass!23"),
            name="Caller",
            plan="FREE",
            organization_id=own_org_id,
            org_role="ORG_ADMIN",
            onboarding_complete=True,
        ))
        await db.commit()

    token = create_access_token({"sub": str(caller_id), "email": caller_email, "plan": "FREE"})
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        before = await client.get(f"{API}/auth/me", headers=headers)
        assert before.json()["plan"] != "ENTERPRISE"

        res = await client.post(
            f"{API}/organizations/{own_org_id}/members",
            json={"email": caller_email, "org_role": "ORG_ADMIN", "team_id": str(foreign_team_id), "team_role": "Engineer"},
            headers=headers,
        )
        print(f"[evidence] POST /organizations/{{own}}/members team_id=<team in another org> -> {res.status_code} {res.text[:200]}")

        after = await client.get(f"{API}/auth/me", headers=headers)

    async with SessionLocal() as db:
        caller = (await db.execute(select(User).where(User.id == caller_id))).scalar_one()

    assert res.status_code in (400, 403, 404), (
        f"a team in another organization was accepted: {res.status_code} {res.text[:300]}"
    )
    assert caller.team_id is None, f"caller was placed in a foreign team {caller.team_id}"
    assert after.json()["plan"] != "ENTERPRISE", (
        f"caller's effective plan rose to {after.json()['plan']} by joining a foreign team"
    )
