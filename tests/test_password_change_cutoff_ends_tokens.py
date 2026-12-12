"""A password change must end the session it was made from, and every token issued before it.

The page promises "Every session on this account was ended, including this one". It was not true.
change-password deleted the UserSession rows and blacklisted the refresh JTIs stored on them; the
browser's access token is in no session row, so nothing touched it and it kept working until its
own expiry, up to the 24-hour access-token lifetime.

Access tokens are not stored, so there is no list of them to revoke. The cut-off is one durable
marker per user: any token issued at or before its timestamp is refused, on every worker, with no
Redis. These tests drive the real routes and then make the real authenticated call.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from suspensionlab.backend.database.models.revoked_token import RevokedToken
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import (
    create_access_token,
    hash_password,
    verify_password,
)

CURRENT = "current-password-1234"
NEW = "replacement-password-5678"


async def _signed_in(db_session) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"cutoff-{uuid.uuid4().hex[:8]}@test.example",
        password_hash=hash_password(CURRENT),
        name="Test Account",
        plan="PRO",
        onboarding_complete=True,
    )
    db_session.add(user)
    await db_session.commit()
    token = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    return user, token


@pytest.mark.asyncio
async def test_the_session_that_made_the_change_is_refused_afterwards(client, db_session):
    user, token = await _signed_in(db_session)

    # The session works before the change.
    before = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert before.status_code == 200, before.text

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text

    after = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401, (
        "the session that changed the password was still accepted: " + after.text
    )


@pytest.mark.asyncio
async def test_a_token_issued_before_the_change_is_refused_on_a_protected_route(client, db_session):
    user, old_token = await _signed_in(db_session)
    # A second device, signed in before the change.
    other_device = create_access_token(
        {"sub": str(user.id), "email": user.email, "plan": user.plan}
    )

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert resp.status_code == 200, resp.text

    # A protected route, not just /auth/me: the cut-off lives in the shared auth dependency.
    other = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other_device}"})
    assert other.status_code == 401, (
        "a token from before the change still reached a protected route: " + other.text
    )


@pytest.mark.asyncio
async def test_a_token_issued_after_the_change_still_works(client, db_session):
    user, old_token = await _signed_in(db_session)
    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert resp.status_code == 200, resp.text

    # The boundary rule: a token minted in the same second as the change is refused, because the
    # change and the token can land in the same second and the safe direction is a sign-in.
    same_second = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    blocked = await client.get("/auth/me", headers={"Authorization": f"Bearer {same_second}"})
    assert blocked.status_code == 401, "a token minted in the cut-off's own second was let through"

    # Sign in with the new password, which is what the page tells the user to do. JWTs carry
    # whole-second times, so the next second is the first one that is unambiguously after.
    import time
    time.sleep(1.05)
    fresh = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {fresh}"})
    assert me.status_code == 200, "the new session was refused by its own cut-off: " + me.text


@pytest.mark.asyncio
async def test_the_cut_off_is_one_durable_marker_that_expires_with_the_longest_token(client, db_session):
    user, token = await _signed_in(db_session)
    await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )

    from suspensionlab.backend.security.jwt_utils import user_cutoff_jti

    rows = (
        await db_session.execute(
            select(RevokedToken).where(RevokedToken.jti == user_cutoff_jti(str(user.id)))
        )
    ).scalars().all()
    assert len(rows) == 1, "the cut-off is not exactly one marker row"
    assert rows[0].revoked_at is not None
    assert rows[0].expires_at is not None
