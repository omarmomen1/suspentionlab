"""F26 root cause: the browser's cookie-only refresh must not be rejected by body validation.

The frontend posts /auth/refresh with `Content-Type: application/json` and an empty JSON
object `{}` — no refresh_token field — relying on the HttpOnly sl_refresh_token cookie.
RefreshRequest declared `refresh_token: str` as required, so FastAPI answered 422 at
validation time and the handler's own cookie fallback never ran. Every 401 in the app
therefore became "Session expired" while nothing rotated and nothing was revoked, which
is why the active-session count only ever grew.

These tests fail on the pre-fix code (422) and pass once the body may be empty.
"""
import datetime
import uuid

import pytest

from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.database.models.user_session import UserSession
from suspensionlab.backend.security.jwt_utils import create_refresh_token, decode_refresh_token, hash_password
from suspensionlab.shared.models import PlanTier


@pytest.mark.asyncio
async def test_empty_json_body_is_not_rejected_by_validation(client):
    """The exact request the browser sends must reach the handler, not fail validation."""
    res = await client.post("/api/v1/auth/refresh", json={})
    assert res.status_code != 422, res.text[:400]
    # With no refresh cookie the handler itself answers; that is the reachable path.
    assert res.status_code == 401, res.text[:400]
    assert "Refresh token missing" in res.text


@pytest.mark.asyncio
async def test_empty_json_body_with_cookie_rotates_the_session(client, db_session):
    """Cookie-only callers get a rotated session from the same empty body."""
    email = f"cookiebody_{uuid.uuid4().hex[:8]}@example.com"
    user = User(email=email, password_hash=hash_password("CookieBody12345!"), name="C", plan=PlanTier.FREE)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    tok = create_refresh_token({"sub": str(user.id), "email": email, "plan": "FREE"})
    payload = decode_refresh_token(tok)
    db_session.add(UserSession(
        user_id=user.id,
        jti=payload["jti"],
        user_agent="t",
        ip_address="127.0.0.1",
        device_type="Desktop",
        expires_at=datetime.datetime.utcnow() + datetime.timedelta(days=1),
    ))
    await db_session.commit()

    res = await client.post("/api/v1/auth/refresh", json={}, cookies={"sl_refresh_token": tok})
    assert res.status_code == 200, res.text[:400]
    assert res.json().get("refresh_token"), res.text[:400]
    assert "set-cookie" in {k.lower() for k in res.headers.keys()}


@pytest.mark.asyncio
async def test_bodyless_refresh_still_works_for_cookie_callers(client, db_session):
    """No body at all keeps working (the path a fixed client uses)."""
    email = f"cookiebody2_{uuid.uuid4().hex[:8]}@example.com"
    user = User(email=email, password_hash=hash_password("CookieBody12345!"), name="C", plan=PlanTier.FREE)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    tok = create_refresh_token({"sub": str(user.id), "email": email, "plan": "FREE"})
    payload = decode_refresh_token(tok)
    db_session.add(UserSession(
        user_id=user.id,
        jti=payload["jti"],
        user_agent="t",
        ip_address="127.0.0.1",
        device_type="Desktop",
        expires_at=datetime.datetime.utcnow() + datetime.timedelta(days=1),
    ))
    await db_session.commit()

    res = await client.post("/api/v1/auth/refresh", cookies={"sl_refresh_token": tok})
    assert res.status_code == 200, res.text[:400]
    assert res.json().get("refresh_token"), res.text[:400]
