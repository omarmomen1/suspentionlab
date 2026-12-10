"""A revoked licence jti is refused; a live one still upgrades the account.

Revocation is the only way to kill one licence key without reissuing everyone
else's, so the licence path has to consult the same revocation stores the JWT
path does: the in-memory registry, Redis, and the durable revoked_tokens table.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.api.main import app
from suspensionlab.backend.api.routes import gumroad_routes
from suspensionlab.backend.config import settings
from suspensionlab.backend.database.models.revoked_token import RevokedToken
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.backend.security.jwt_utils import TokenRevocationRegistry, hash_password
from suspensionlab.backend.security.license_keys import generate_license_key, verify_license_key

SECRET = "licence_revocation_test_secret_1234567890abcdef"


@pytest.fixture(autouse=True)
def _clear_revocation_registry():
    TokenRevocationRegistry._revoked_jtis.clear()
    yield
    TokenRevocationRegistry._revoked_jtis.clear()


async def _user(db: AsyncSession, email: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password("StrongPass123!"),
        name="Revocation Tester",
        plan="FREE",
        onboarding_complete=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def _act_as(user: User) -> None:
    app.dependency_overrides[verify_api_key] = lambda: UserContext(
        user_id=str(user.id),
        plan=user.plan,
        email=user.email,
        name=user.name or "",
        onboarding_complete=True,
    )


def _mock_gumroad():
    """Stand in for Gumroad so a self-issued key never reaches it."""
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.post = AsyncMock()
    httpx_mock = MagicMock()
    httpx_mock.AsyncClient.return_value = client
    return httpx_mock, client


@pytest.mark.asyncio
async def test_revoked_licence_jti_is_refused(client: AsyncClient, db_session: AsyncSession):
    user = await _user(db_session, "revoked_licence@example.com")
    jti = f"revoked-{uuid.uuid4().hex[:8]}"

    with patch.object(settings, "jwt_secret_key", SECRET):
        key = generate_license_key("PRO", days=30, jti=jti)
        assert verify_license_key(key).jti == jti

        # The durable revocation row, as a revocation written while Redis was
        # down would leave it.
        db_session.add(RevokedToken(jti=jti, reason="test"))
        await db_session.commit()

        _act_as(user)
        httpx_mock, gumroad_client = _mock_gumroad()
        with patch.object(gumroad_routes, "httpx", httpx_mock):
            resp = await client.post("/api/v1/billing/verify-license", json={"license_key": key})
        gumroad_client.post.assert_not_called()

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == "This license key has been revoked."
    await db_session.refresh(user)
    assert user.plan == "FREE"
    assert user.gumroad_license_key is None


@pytest.mark.asyncio
async def test_revocation_in_the_fast_registry_is_enough(client: AsyncClient, db_session: AsyncSession):
    user = await _user(db_session, "registry_licence@example.com")
    jti = f"registry-{uuid.uuid4().hex[:8]}"

    with patch.object(settings, "jwt_secret_key", SECRET):
        key = generate_license_key("PRO", days=30, jti=jti)
        TokenRevocationRegistry.revoke_jti(jti)
        _act_as(user)
        httpx_mock, _ = _mock_gumroad()
        with patch.object(gumroad_routes, "httpx", httpx_mock):
            resp = await client.post("/api/v1/billing/verify-license", json={"license_key": key})

    assert resp.status_code == 403, resp.text


@pytest.mark.asyncio
async def test_live_licence_key_still_works(client: AsyncClient, db_session: AsyncSession):
    user = await _user(db_session, "live_licence@example.com")

    with patch.object(settings, "jwt_secret_key", SECRET):
        key = generate_license_key("PRO", days=30, jti=f"live-{uuid.uuid4().hex[:8]}")
        _act_as(user)
        httpx_mock, gumroad_client = _mock_gumroad()
        with patch.object(gumroad_routes, "httpx", httpx_mock):
            resp = await client.post("/api/v1/billing/verify-license", json={"license_key": key})
        gumroad_client.post.assert_not_called()

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    await db_session.refresh(user)
    assert user.plan == "PRO"
    assert user.gumroad_license_key == key


def test_legacy_key_carrying_max_uses_still_verifies():
    """Keys minted before max_uses was dropped must keep verifying.

    The claim is ignored, not rejected: those keys are in customers' hands.
    """
    payload = {
        "plan": "PRO",
        "max_uses": 1,
        "exp": int(time.time()) + 3600,
        "jti": "legacy-jti",
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    sig = hmac.new(SECRET.encode("utf-8"), f"SLPRO-PRO-{b64}".encode("utf-8"), hashlib.sha256).digest()
    token = f"SLPRO-PRO-{b64}." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii")

    with patch.object(settings, "jwt_secret_key", SECRET):
        verified = verify_license_key(token)

    assert verified.plan.value == "PRO"
    assert verified.jti == "legacy-jti"
    assert not hasattr(verified, "max_uses")


@pytest.mark.asyncio
async def test_durable_row_refuses_the_key_even_when_the_fast_path_says_no(
    client: AsyncClient, db_session: AsyncSession
):
    """Redis and the in-memory registry are optional; the table is not."""
    user = await _user(db_session, "durable_only@example.com")
    jti = f"durable-{uuid.uuid4().hex[:8]}"

    with patch.object(settings, "jwt_secret_key", SECRET):
        key = generate_license_key("PRO", days=30, jti=jti)
        db_session.add(RevokedToken(jti=jti, reason="test"))
        await db_session.commit()
        _act_as(user)
        httpx_mock, _ = _mock_gumroad()
        with patch.object(gumroad_routes, "is_jti_revoked", AsyncMock(return_value=False)), patch.object(
            gumroad_routes, "httpx", httpx_mock
        ):
            resp = await client.post("/api/v1/billing/verify-license", json={"license_key": key})

    assert resp.status_code == 403, resp.text


@pytest.mark.asyncio
async def test_a_broken_revocation_check_upgrades_nothing(
    client: AsyncClient, db_session: AsyncSession
):
    """If the revocation store cannot be read, the request dies before the upgrade."""
    user = await _user(db_session, "fail_closed@example.com")

    with patch.object(settings, "jwt_secret_key", SECRET):
        key = generate_license_key("PRO", days=30)
        _act_as(user)
        httpx_mock, _ = _mock_gumroad()
        with patch.object(
            gumroad_routes,
            "_license_jti_revoked",
            AsyncMock(side_effect=RuntimeError("revocation store unavailable")),
        ), patch.object(gumroad_routes, "httpx", httpx_mock):
            resp = await client.post("/api/v1/billing/verify-license", json={"license_key": key})

    assert resp.status_code >= 500, resp.text
    await db_session.refresh(user)
    assert user.plan == "FREE"
    assert user.gumroad_license_key is None
