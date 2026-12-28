"""Revocation must fail closed when the durable store cannot be read.

The durable revoked_tokens table is the last word on whether a session may still be used.
When it could not be read, both lookups used to answer "not revoked" - a clean pass for a
token that may well have been revoked. These tests pin the other direction: an unreadable
store refuses the token, with a code a client can tell apart from an ordinary revocation, and
the refusal is loud on the way out. The Redis answer is still an answer and is unchanged.

Written against the current call sites: verify_api_key's bearer path and the route helper
that four doors share (verify, refresh, /auth/me, logout).
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import Request

from suspensionlab.backend.core.errors import AuthenticationError
from suspensionlab.backend.security.jwt_utils import (
    RevocationStateUnavailable,
    TokenRevocationRegistry,
    create_access_token,
    decode_access_token,
    is_jti_revoked,
    revocation_state,
)


def _unreadable_db():
    """A session whose every query fails, the way an unreachable store does."""
    db = AsyncMock()
    db.execute.side_effect = OSError("durable revocation store is unreachable")
    return db


def _request():
    req = MagicMock(spec=Request)
    req.client.host = "127.0.0.1"
    req.cookies = {}
    return req


@pytest.mark.asyncio
async def test_revocation_state_raises_when_store_unreadable():
    """Neither the jti nor the account cut-off can be established, so neither is answered."""
    with pytest.raises(RevocationStateUnavailable):
        await revocation_state("jti-" + uuid.uuid4().hex, str(uuid.uuid4()), db=_unreadable_db())


@pytest.mark.asyncio
async def test_is_jti_revoked_raises_when_store_unreadable():
    """The single-jti lookup fails closed too, through its own durable fallback."""
    # Redis is the fast path and an answer from it is still an answer, so it is taken out
    # of the way here to reach the durable fallback the fix is about.
    with patch(
        "suspensionlab.backend.core.redis_client.get_async_redis_conn", return_value=None
    ), patch(
        "suspensionlab.backend.database.core.SessionLocal",
        side_effect=OSError("durable revocation store is unreachable"),
    ):
        with pytest.raises(RevocationStateUnavailable):
            await is_jti_revoked("jti-" + uuid.uuid4().hex)


@pytest.mark.asyncio
async def test_bearer_path_refuses_when_store_unreadable():
    """An unreadable store refuses the request, and says why with its own code."""
    from suspensionlab.backend.security.auth import verify_api_key

    token = create_access_token(
        {"sub": str(uuid.uuid4()), "plan": "ENTERPRISE", "email": "engineer@race.com"}
    )
    with pytest.raises(AuthenticationError) as excinfo:
        await verify_api_key(
            request=_request(), api_key=None, bearer=f"Bearer {token}", db=_unreadable_db()
        )
    assert excinfo.value.code == "revocation_state_unavailable"


@pytest.mark.asyncio
async def test_route_helper_refuses_with_its_own_code():
    """The helper behind verify, refresh, /auth/me and logout carries the same refusal."""
    from suspensionlab.backend.api.routes.auth_routes import _is_revoked

    with patch(
        "suspensionlab.backend.api.routes.auth_routes.is_jti_revoked",
        side_effect=RevocationStateUnavailable("store unreadable"),
    ):
        with pytest.raises(AuthenticationError) as excinfo:
            await _is_revoked("jti-" + uuid.uuid4().hex)
    assert excinfo.value.code == "revocation_state_unavailable"


@pytest.mark.asyncio
async def test_redis_answer_still_wins():
    """Control: an answer from the store's fast path is still an answer, not an outage."""
    jti = "jti-" + uuid.uuid4().hex
    TokenRevocationRegistry.revoke_jti(jti)
    try:
        assert await revocation_state(jti, str(uuid.uuid4()), db=_unreadable_db()) == (True, None)
    finally:
        TokenRevocationRegistry._revoked_jtis.discard(jti)
