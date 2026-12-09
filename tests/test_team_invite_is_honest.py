"""Inviting an address that has no account must not report success.

POST /organizations/{org_id}/members used to create a full user row for any address the admin
typed - random password, onboarding_complete=True, plan=ENTERPRISE - and return 201. Nothing was
sent to that address, nothing was created that the person could use, and the admin was told it
worked. This application has no mailer, so the honest answer is to say so and create nothing.
"""
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token

GHOST = "no-such-person@suspensionlab.invalid"


async def _admin_with_org():
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    email = f"admin-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
    team_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(Organization(id=org_id, name="Acme", slug=f"acme-{org_id.hex[:8]}"))
        db.add(
            User(
                id=user_id,
                email=email,
                password_hash="test_pw_hash",
                organization_id=org_id,
                team_id=team_id,
                org_role="ORG_ADMIN",
                team_role="Owner",
                plan="ENTERPRISE",
            )
        )
        await db.commit()
    token = create_access_token(
        {
            "sub": str(user_id),
            "user_id": str(user_id),
            "email": email,
            "role": "ENGINEER",
            "plan": "ENTERPRISE",
            "organization_id": str(org_id),
            "team_id": str(team_id),
        }
    )
    return str(org_id), token


@pytest.mark.asyncio
async def test_inviting_an_address_with_no_account_says_so_and_creates_nothing():
    org_id, token = await _admin_with_org()
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/organizations/{org_id}/members",
            json={"email": GHOST, "name": "Nobody", "org_role": "MEMBER"},
            headers=headers,
        )

    assert resp.status_code == 409, (
        f"expected an explicit refusal for an address with no account, got {resp.status_code}: "
        f"{resp.text}"
    )
    detail = resp.json()["detail"]
    assert "Nothing was sent" in detail
    assert "no account was created" in detail

    async with SessionLocal() as db:
        ghost = (
            await db.execute(select(User).where(User.email == GHOST))
        ).scalar_one_or_none()
    assert ghost is None, (
        "a user row was created for an address that never signed up; the admin was told the "
        "invite worked and the person was never told anything"
    )
