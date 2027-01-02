"""A refresh must renew the readable hint cookie in the shape the login gave it.

/auth/refresh rewrote sl_token and sl_refresh_token and left sl_authed alone, so after seven days
of continuous refreshing the hint expired while the session behind it was still valid. The only
visible effect is on /auth/login, where the hint decides whether a signed-in visitor is bounced
away from the form: with the hint gone they are shown the form.

Two shapes exist and they must not be flattened into one. Email, second-login and trial logins set
sl_authed with no Max-Age (a session cookie); SAML and SSO set it for seven days. A refresh that
always set seven days would silently turn session cookies into week-long ones, and a refresh that
always omitted it would expire the SAML hint early. The shape travels in the refresh token's
"flow" claim, because the browser never sends a cookie's Max-Age back to the server.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_refresh_token, hash_password

WEEK = 60 * 60 * 24 * 7


async def _user(db_session) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"hint-{uuid.uuid4().hex[:8]}@test.example",
        password_hash=hash_password("some-password-1234"),
        name="Test Account",
        plan="PRO",
        onboarding_complete=True,
    )
    db_session.add(user)
    await db_session.commit()
    return user


def _set_cookie(resp, name: str) -> str:
    for header in resp.headers.get_list("set-cookie"):
        if header.startswith(f"{name}="):
            return header
    return ""


@pytest.mark.asyncio
async def test_refresh_renews_the_hint_for_a_session_cookie_login(client, db_session):
    user = await _user(db_session)
    # The email/trial shape: no flow claim.
    token = create_refresh_token({"sub": str(user.id), "email": user.email, "plan": user.plan})

    resp = await client.post("/auth/refresh", cookies={"sl_refresh_token": token})

    assert resp.status_code == 200, resp.text
    hint = _set_cookie(resp, "sl_authed")
    assert hint, "refresh did not renew sl_authed, so the hint expires while the session lives"
    assert "max-age" not in hint.lower(), (
        "a session-cookie login's hint was renewed as a persistent cookie: " + hint
    )


@pytest.mark.asyncio
async def test_refresh_keeps_the_seven_day_shape_for_a_persistent_login(client, db_session):
    user = await _user(db_session)
    # The SAML/SSO shape.
    token = create_refresh_token(
        {"sub": str(user.id), "email": user.email, "flow": "persistent"}
    )

    resp = await client.post("/auth/refresh", cookies={"sl_refresh_token": token})

    assert resp.status_code == 200, resp.text
    hint = _set_cookie(resp, "sl_authed")
    assert hint, "refresh did not renew sl_authed"
    assert f"max-age={WEEK}" in hint.lower(), (
        "a seven-day login's hint was renewed as a session cookie: " + hint
    )


@pytest.mark.asyncio
async def test_the_rotated_refresh_token_carries_the_flow_forward(client, db_session):
    user = await _user(db_session)
    token = create_refresh_token(
        {"sub": str(user.id), "email": user.email, "flow": "persistent"}
    )

    resp = await client.post("/auth/refresh", cookies={"sl_refresh_token": token})
    assert resp.status_code == 200, resp.text

    from suspensionlab.backend.security.jwt_utils import decode_refresh_token

    rotated = decode_refresh_token(resp.json()["refresh_token"])
    assert rotated and rotated.get("flow") == "persistent", (
        "the shape was lost on rotation, so the second refresh would shorten the hint"
    )
