"""Changing a password must end every session that was opened with the old one.

There was no change-password route at all: the only way to replace a password was the emailed
reset token, which needs working transactional mail. So an account whose password was disclosed
had no in-app way to stop it being used.

These tests drive the real route through the app. The session assertions are the ones that
matter: a change-password that sets the new hash but leaves the old sessions alive leaves
whoever holds the previous password signed in for the rest of the access-token lifetime.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from suspensionlab.backend.database.models.user_session import UserSession
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import (
    create_access_token,
    hash_password,
    verify_password,
)

CURRENT = "current-password-1234"
NEW = "replacement-password-5678"


async def _user_with_session(db_session) -> tuple[User, UserSession, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"change-password-{uuid.uuid4().hex[:8]}@test.example",
        password_hash=hash_password(CURRENT),
        name="Test Account",
        plan="PRO",
        onboarding_complete=True,
    )
    db_session.add(user)
    await db_session.flush()

    refresh = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    from suspensionlab.backend.security.jwt_utils import decode_access_token

    jti = decode_access_token(refresh)["jti"]
    session = UserSession(
        user_id=user.id,
        jti=jti,
        user_agent="test",
        ip_address="127.0.0.1",
        device_type="Desktop",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
    )
    db_session.add(session)
    await db_session.commit()
    return user, session, refresh


@pytest.mark.asyncio
async def test_the_route_exists(client):
    resp = await client.post("/auth/change-password", json={"current_password": CURRENT, "new_password": NEW})
    # No token: the route answers 401. What must not happen is 404/405, which is what an
    # account with no way to change its password looks like from outside.
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_changing_the_password_replaces_the_hash_and_ends_every_session(client, db_session):
    user, session, token = await _user_with_session(db_session)

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text

    await db_session.refresh(user)
    ok_new, _ = verify_password(NEW, user.password_hash)
    ok_old, _ = verify_password(CURRENT, user.password_hash)
    assert ok_new is True
    assert ok_old is False

    remaining = (await db_session.execute(select(UserSession).where(UserSession.user_id == user.id))).scalars().all()
    assert remaining == [], "a session opened with the old password survived the change"

    # The old token must not be usable any more either.
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 401, me.text


@pytest.mark.asyncio
async def test_a_wrong_current_password_changes_nothing(client, db_session):
    user, session, token = await _user_with_session(db_session)

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": "not-the-current-password", "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400, resp.text

    await db_session.refresh(user)
    ok_current, _ = verify_password(CURRENT, user.password_hash)
    assert ok_current is True
    still_there = (await db_session.execute(select(UserSession).where(UserSession.user_id == user.id))).scalars().all()
    assert len(still_there) == 1, "a refused change revoked the caller's own session"


@pytest.mark.asyncio
async def test_a_short_new_password_is_refused(client, db_session):
    user, session, token = await _user_with_session(db_session)

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": "short"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422, resp.text
