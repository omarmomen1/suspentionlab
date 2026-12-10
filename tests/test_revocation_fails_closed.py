"""
tests/test_revocation_fails_closed.py
=====================================
is_jti_revoked() used to answer False when its own durable fallback could not be
read, so a revoked token was accepted whenever the revocation store was
unavailable - fail open on the one check that decides whether a session may
still be used. These tests pin the closed behaviour and the shape of the refusal.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Request

from suspensionlab.backend.core.errors import AuthenticationError
from suspensionlab.backend.security import jwt_utils
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.backend.security.jwt_utils import (
    RevocationStateUnavailable,
    TokenRevocationRegistry,
    create_access_token,
    is_jti_revoked,
)


def _redis_absent(monkeypatch):
    monkeypatch.setattr(jwt_utils, "get_async_redis_conn", lambda: None, raising=False)
    import suspensionlab.backend.core.redis_client as redis_client
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)


def _durable_store_unreadable(monkeypatch):
    import suspensionlab.backend.database.core as db_core

    def _boom():
        raise RuntimeError("durable revocation store is unreachable")

    monkeypatch.setattr(db_core, "SessionLocal", _boom)


@pytest.mark.asyncio
async def test_unreadable_durable_store_raises_instead_of_answering_not_revoked(monkeypatch):
    _redis_absent(monkeypatch)
    _durable_store_unreadable(monkeypatch)

    with pytest.raises(RevocationStateUnavailable):
        await is_jti_revoked(f"jti-{uuid.uuid4()}")


@pytest.mark.asyncio
async def test_a_revoked_token_is_refused_when_revocation_state_cannot_be_established(monkeypatch):
    """The refusal is a 401 with a reason, not a 500 a client might retry."""
    user_id = str(uuid.uuid4())
    token = create_access_token({"sub": user_id, "plan": "PRO", "email": "engineer@race.com"})

    async def _unavailable(_jti):
        raise RevocationStateUnavailable("revocation store unreadable")

    monkeypatch.setattr(jwt_utils, "is_jti_revoked", _unavailable)

    request = MagicMock(spec=Request)
    request.client.host = "127.0.0.1"
    request.cookies = {}

    with pytest.raises(AuthenticationError) as caught:
        await verify_api_key(
            request=request,
            api_key=None,
            bearer=f"Bearer {token}",
            db=AsyncMock(),
        )

    err = caught.value
    assert err.status_code == 401, err.status_code
    assert err.code == "revocation_state_unavailable", err.code
    assert "revocation store" in err.message.lower(), err.message
    assert "sign in again" in err.message.lower(), err.message


@pytest.mark.asyncio
async def test_the_closed_refusal_is_distinct_from_a_known_revocation(monkeypatch):
    """A client can tell "this session was revoked" from "we could not check"."""
    user_id = str(uuid.uuid4())
    token = create_access_token({"sub": user_id, "plan": "PRO", "email": "engineer@race.com"})
    payload = jwt_utils.decode_access_token(token)

    TokenRevocationRegistry.revoke_jti(payload["jti"])
    request = MagicMock(spec=Request)
    request.client.host = "127.0.0.1"
    request.cookies = {}

    with pytest.raises(AuthenticationError) as caught:
        await verify_api_key(request=request, api_key=None, bearer=f"Bearer {token}", db=AsyncMock())

    assert caught.value.code == "token_revoked", caught.value.code
    assert caught.value.status_code == 401


@pytest.mark.asyncio
async def test_the_refresh_path_refuses_too(monkeypatch):
    """_is_revoked is the refresh route's door; it must close the same way."""
    from suspensionlab.backend.api.routes import auth_routes

    async def _unavailable(_jti):
        raise RevocationStateUnavailable("revocation store unreadable")

    monkeypatch.setattr(auth_routes, "is_jti_revoked", _unavailable)

    with pytest.raises(AuthenticationError) as caught:
        await auth_routes._is_revoked(f"jti-{uuid.uuid4()}")

    assert caught.value.status_code == 401
    assert caught.value.code == "revocation_state_unavailable"
