"""Wave 58: a just-rotated refresh token tolerates a benign replay; later replay still wipes sessions."""
import time
import uuid

import pytest
from sqlalchemy import select

from suspensionlab.backend.api.routes import auth_routes
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.database.models.user_session import UserSession
from suspensionlab.backend.security.jwt_utils import create_refresh_token, decode_refresh_token, hash_password
from suspensionlab.shared.models import PlanTier


async def _user_with_session(db_session):
    email = f"grace_{uuid.uuid4().hex[:8]}@example.com"
    u = User(email=email, password_hash=hash_password("GracePass12345!"), name="G", plan=PlanTier.FREE)
    db_session.add(u)
    await db_session.commit()
    await db_session.refresh(u)
    tok = create_refresh_token({"sub": str(u.id), "email": email, "plan": "FREE"})
    pl = decode_refresh_token(tok)
    # An unrelated second session that a reuse wipe would delete.
    other = create_refresh_token({"sub": str(u.id), "email": email, "plan": "FREE"})
    opl = decode_refresh_token(other)
    for p in (pl, opl):
        db_session.add(UserSession(user_id=u.id, jti=p["jti"], user_agent="t", ip_address="127.0.0.1",
                                   device_type="Desktop", expires_at=__import__("datetime").datetime.utcnow()
                                   + __import__("datetime").timedelta(days=1)))
    await db_session.commit()
    return u, tok, opl["jti"]


async def _other_session_alive(db_session, jti):
    res = await db_session.execute(select(UserSession).where(UserSession.jti == jti))
    return res.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_replay_within_grace_is_benign_and_issues_nothing(client, db_session):
    u, tok, other_jti = await _user_with_session(db_session)
    first = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    assert first.status_code == 200 and first.json()["refresh_token"]
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    assert replay.status_code == 200
    assert replay.json() == {"status": "already_rotated"}
    assert "refresh_token" not in replay.json() and "token" not in replay.json()
    assert "set-cookie" not in {k.lower() for k in replay.headers.keys()}
    assert await _other_session_alive(db_session, other_jti), "grace replay must not wipe sessions"


@pytest.mark.asyncio
async def test_replay_after_grace_wipes_sessions_as_before(client, db_session, monkeypatch):
    u, tok, other_jti = await _user_with_session(db_session)
    first = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    assert first.status_code == 200
    # Age the rotation mark past the grace window.
    pl = decode_refresh_token(tok)
    auth_routes._ROTATED_AT[pl["jti"]] = time.time() - (auth_routes.REFRESH_REPLAY_GRACE_SECONDS + 5)
    # No Redis mark either (a real Redis key would have expired after the grace window).
    monkeypatch.setattr("suspensionlab.backend.core.redis_client.get_async_redis_conn", lambda: None)
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    assert replay.status_code == 401, (replay.status_code, replay.text[:200], auth_routes._ROTATED_AT.get(pl["jti"]))
    assert not await _other_session_alive(db_session, other_jti), "strict replay detection must still wipe"


@pytest.mark.asyncio
async def test_logged_out_token_is_never_graced(client, db_session):
    u, tok, other_jti = await _user_with_session(db_session)
    pl = decode_refresh_token(tok)
    await auth_routes._blacklist_jti(pl, reason="logout")
    res = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    assert res.status_code == 401
