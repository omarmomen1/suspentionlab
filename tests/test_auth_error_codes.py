"""
A refused token must say which refusal it was.

Every one of these is a 401, but they are not the same event: an expired session is a
normal end of session ("sign in again"), a revoked one is a session that was deliberately
ended, and a malformed token was never a session. The client needs a stable code to tell
them apart; the human sentence has to stay readable either way.
"""
import uuid
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Request

from suspensionlab.backend.core.errors import AuthenticationError
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.backend.security.jwt_utils import (
    create_access_token,
    create_refresh_token,
    decode_access_token_with_reason,
)


def _request() -> MagicMock:
    req = MagicMock(spec=Request)
    req.client.host = "127.0.0.1"
    req.cookies = {}
    req.headers = {}
    return req


@pytest.mark.asyncio
async def test_revoked_token_carries_its_own_code():
    from suspensionlab.backend.security.jwt_utils import decode_access_token
    from suspensionlab.backend.security.jwt_utils import TokenRevocationRegistry

    token = create_access_token({"sub": str(uuid.uuid4()), "plan": "PRO"})
    jti = decode_access_token(token)["jti"]
    TokenRevocationRegistry.revoke_jti(jti)

    with pytest.raises(AuthenticationError) as caught:
        await verify_api_key(request=_request(), api_key=None, bearer=f"Bearer {token}", db=AsyncMock())

    assert caught.value.code == "token_revoked"
    assert caught.value.status_code == 401
    # The sentence a person reads is unchanged.
    assert "Token has been revoked." in caught.value.message


@pytest.mark.asyncio
async def test_expired_token_carries_its_own_code():
    token = create_access_token({"sub": str(uuid.uuid4()), "plan": "PRO"}, expires_delta=timedelta(minutes=-5))

    with pytest.raises(AuthenticationError) as caught:
        await verify_api_key(request=_request(), api_key=None, bearer=f"Bearer {token}", db=AsyncMock())

    assert caught.value.code == "token_expired"
    assert caught.value.status_code == 401
    assert "expired" in caught.value.message.lower()


@pytest.mark.asyncio
async def test_malformed_token_is_not_reported_as_revoked_or_expired():
    with pytest.raises(AuthenticationError) as caught:
        await verify_api_key(request=_request(), api_key=None, bearer="Bearer not.a.jwt", db=AsyncMock())

    assert caught.value.code == "token_invalid"
    assert caught.value.code not in ("token_revoked", "token_expired")


def test_decode_reports_why_it_refused():
    valid = create_access_token({"sub": str(uuid.uuid4())})
    payload, refusal = decode_access_token_with_reason(valid)
    assert payload is not None and refusal is None

    expired = create_access_token({"sub": str(uuid.uuid4())}, expires_delta=timedelta(seconds=-1))
    payload, refusal = decode_access_token_with_reason(expired)
    assert payload is None and refusal == "expired"

    refresh = create_refresh_token({"sub": str(uuid.uuid4())})
    payload, refusal = decode_access_token_with_reason(refresh)
    assert payload is None and refusal == "invalid"

    payload, refusal = decode_access_token_with_reason("not.a.jwt")
    assert payload is None and refusal == "invalid"


@pytest.mark.asyncio
async def test_auth_me_tells_the_page_which_refusal_it_was():
    """/auth/me is the call the sign-in page and the entitlement check make. It has to
    say "no cookie" (a signed-out visitor) apart from "revoked" / "expired" (a session
    that ended), because only the second should clear the cookie and offer sign-in."""
    from suspensionlab.backend.api.routes.auth_routes import get_me
    from suspensionlab.backend.security.jwt_utils import TokenRevocationRegistry, decode_access_token

    def request_with(cookies):
        r = MagicMock(spec=Request)
        r.headers = {}
        r.cookies = cookies
        return r

    with pytest.raises(AuthenticationError) as no_cookie:
        await get_me(request_with({}), db=AsyncMock())
    assert no_cookie.value.code == "auth_required"

    revoked = create_access_token({"sub": str(uuid.uuid4()), "plan": "PRO"})
    TokenRevocationRegistry.revoke_jti(decode_access_token(revoked)["jti"])
    with pytest.raises(AuthenticationError) as revoked_err:
        await get_me(request_with({"sl_token": revoked}), db=AsyncMock())
    assert revoked_err.value.code == "token_revoked"

    expired = create_access_token({"sub": str(uuid.uuid4()), "plan": "PRO"}, expires_delta=timedelta(minutes=-5))
    with pytest.raises(AuthenticationError) as expired_err:
        await get_me(request_with({"sl_token": expired}), db=AsyncMock())
    assert expired_err.value.code == "token_expired"
