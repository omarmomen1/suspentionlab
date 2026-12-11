"""
tests/test_revocation_write_fails_closed.py
===========================================
A revocation that is not written durably is not a revocation: the in-memory set
dies with the process and the Redis key dies with the cache, so the token works
again. record_revoked_jti used to swallow that failure, which made a logout (and
a refresh rotation) answer success while the old token stayed live in the table.
"""

import uuid
from unittest.mock import AsyncMock

import pytest

from suspensionlab.backend.api.routes import auth_routes
from suspensionlab.backend.core.errors import RevocationWriteFailedError
from suspensionlab.backend.security import jwt_utils
from suspensionlab.backend.security.jwt_utils import RevocationWriteFailed


@pytest.mark.asyncio
async def test_a_failed_durable_write_raises_instead_of_passing(monkeypatch):
    import suspensionlab.backend.database.core as db_core

    class _Session:
        async def __aenter__(self):
            raise RuntimeError("primary is down")

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(db_core, "SessionLocal", lambda: _Session())

    with pytest.raises(RevocationWriteFailed):
        await jwt_utils.record_revoked_jti(f"jti-{uuid.uuid4()}", 2_000_000_000, "logout")


@pytest.mark.asyncio
async def test_blacklisting_refuses_when_the_write_fails(monkeypatch):
    async def _failed(*_a, **_k):
        raise RevocationWriteFailed("durable store refused the write")

    monkeypatch.setattr(jwt_utils, "record_revoked_jti", _failed)

    with pytest.raises(RevocationWriteFailedError) as caught:
        await auth_routes._blacklist_jti(
            {"jti": f"jti-{uuid.uuid4()}", "sub": str(uuid.uuid4()), "exp": 2_000_000_000},
            reason="logout",
        )

    err = caught.value
    assert err.status_code == 503, err.status_code
    assert err.code == "revocation_write_failed", err.code
    assert "could not be ended" in err.message, err.message
    assert "try again" in err.message.lower(), err.message


@pytest.mark.asyncio
async def test_the_rotation_path_refuses_the_same_way(monkeypatch):
    """Rotation is the one that runs on every refresh; it must not report success."""
    async def _failed(*_a, **_k):
        raise RevocationWriteFailed("durable store refused the write")

    monkeypatch.setattr(jwt_utils, "record_revoked_jti", _failed)

    with pytest.raises(RevocationWriteFailedError) as caught:
        await auth_routes._blacklist_jti(
            {"jti": f"jti-{uuid.uuid4()}", "sub": str(uuid.uuid4()), "exp": 2_000_000_000},
            reason="rotation",
        )

    assert caught.value.status_code == 503
    assert caught.value.code == "revocation_write_failed"


@pytest.mark.asyncio
async def test_a_healthy_write_still_succeeds(monkeypatch):
    calls = []

    async def _ok(jti, exp, reason):
        calls.append((jti, exp, reason))

    monkeypatch.setattr(jwt_utils, "record_revoked_jti", _ok)
    jti = f"jti-{uuid.uuid4()}"
    await auth_routes._blacklist_jti({"jti": jti, "sub": str(uuid.uuid4()), "exp": 2_000_000_000}, reason="logout")
    assert calls and calls[0][0] == jti and calls[0][2] == "logout"


@pytest.mark.asyncio
async def test_a_failed_write_leaves_no_trace_anywhere(monkeypatch):
    """The durable write goes first, so a refusal must not leave the token marked."""
    from suspensionlab.backend.security.jwt_utils import TokenRevocationRegistry

    async def _failed(*_a, **_k):
        raise RevocationWriteFailed("durable store refused the write")

    monkeypatch.setattr(jwt_utils, "record_revoked_jti", _failed)
    jti = f"jti-{uuid.uuid4()}"

    with pytest.raises(RevocationWriteFailedError):
        await auth_routes._blacklist_jti({"jti": jti, "exp": 2_000_000_000}, reason="logout")

    assert TokenRevocationRegistry.is_revoked(jti) is False, (
        "a refusal that already marked the token in memory makes the 503 sentence false "
        "and makes a client retry look like a revocation"
    )


def test_the_partial_error_does_not_claim_nothing_changed():
    from suspensionlab.backend.core.errors import RevocationPartiallyAppliedError

    err = RevocationPartiallyAppliedError(
        "Your session could not be ended safely: 2 of the other sessions were ended "
        "and the rest were not. Sign in again to be sure."
    )
    assert err.status_code == 503
    assert err.code == "revocation_write_failed_partial"
    assert "nothing" not in err.message.lower(), "a partial state must not read as no change"
    assert "sign in again" in err.message.lower()
