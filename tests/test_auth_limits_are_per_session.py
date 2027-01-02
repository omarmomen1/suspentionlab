"""The refresh limit is keyed on the session, not the address it came from.

/refresh is the route every returning visitor takes. The browser calls it from `apiFetch` after
a 401, carrying the HttpOnly `sl_refresh_token` cookie. Keyed on the address - which on this
deployment is the studio's private peer, the same value for every visitor - it is one window
shared by everybody, so the sixty-first refresh in a minute is refused for all of them at once.
Refreshes arrive in clusters, because access tokens issued minutes apart expire minutes apart,
which is exactly what a sign-up burst produces. The person at the back of that cluster gets a
429, their refresh fails, and the studio shows them session ended.

These tests pin the replacement: two sessions on one address do not share a window, and one
session is refused after its own limit whatever address it comes from. The address brake is
still mounted and still refuses a flood.

What they cannot prove without a deploy: that the cookie reaches the API as written, and that
the studio's forwarded header is trustworthy. Neither is asserted here.
"""
from __future__ import annotations

import json

import pytest

from suspensionlab.backend.security import rate_limit as rl


def _request(
    token: str | None = None,
    body: dict | None = None,
    peer: str = "10.0.0.5",
    forwarded: str | None = None,
):
    headers = [(b"content-type", b"application/json")]
    if forwarded:
        headers.append((b"x-forwarded-for", forwarded.encode()))
    if token:
        headers.append((b"cookie", f"sl_refresh_token={token}".encode()))
    raw = json.dumps(body).encode() if body is not None else b""

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/v1/auth/refresh",
        "raw_path": b"/api/v1/auth/refresh",
        "query_string": b"",
        "headers": headers,
        "client": (peer, 51234),
        "server": ("api", 443),
    }
    from starlette.requests import Request

    return Request(scope, receive)


class _Response:
    def __init__(self):
        self.headers: dict[str, str] = {}


@pytest.fixture(autouse=True)
def _clean_store():
    rl._fallback_store.clear()
    yield
    rl._fallback_store.clear()


@pytest.mark.asyncio
async def test_two_sessions_from_one_address_do_not_share_a_window():
    """The defect: sixty refreshes from everybody exhausted one window for everybody."""
    limiter = rl.SessionRateLimiter("rate_limit_refresh_session")
    for _ in range(10):
        assert await limiter(_request("token-a"), _Response()) is True
    # A different session, same peer, same (absent) forwarded address, is untouched.
    assert await limiter(_request("token-b"), _Response()) is True


@pytest.mark.asyncio
async def test_one_session_is_limited_whatever_address_it_comes_from():
    """Rotating addresses cannot escape a session limit, which is the property that matters."""
    limiter = rl.SessionRateLimiter("rate_limit_refresh_session")
    for i in range(10):
        assert await limiter(_request("token-c", forwarded=f"203.0.113.{i}"), _Response()) is True
    with pytest.raises(Exception) as refused:
        await limiter(_request("token-c", forwarded="198.51.100.7"), _Response())
    assert "Rate limit" in str(refused.value) or refused.value.__class__.__name__ == "RateLimitExceededError"


@pytest.mark.asyncio
async def test_the_body_field_is_read_when_the_cookie_is_absent():
    """Older bundles post the token in the body; the limit must still follow the session."""
    limiter = rl.SessionRateLimiter("rate_limit_refresh_session")
    for _ in range(10):
        assert await limiter(_request(None, body={"refresh_token": "token-d"}), _Response()) is True
    with pytest.raises(Exception):
        await limiter(_request(None, body={"refresh_token": "token-d"}), _Response())
    # A different session in the body is not affected by the first one's window.
    assert await limiter(_request(None, body={"refresh_token": "token-e"}), _Response()) is True


@pytest.mark.asyncio
async def test_a_request_with_no_session_is_left_to_the_address_brake():
    """No cookie, no body: the session limiter must not invent a shared bucket."""
    limiter = rl.SessionRateLimiter("rate_limit_refresh_session")
    for _ in range(50):
        assert await limiter(_request(), _Response()) is True


def test_the_key_is_a_digest_and_the_token_is_not_in_it():
    """A refresh token is a bearer secret; it must not become a Redis key or a log field."""
    digest = rl._session_digest("super-secret-refresh-token")
    assert digest is not None
    assert digest.startswith("sess:")
    assert "super-secret" not in digest
    assert rl._session_digest("super-secret-refresh-token") == digest
    assert rl._session_digest("another-token") != digest
    assert rl._session_digest(None) is None
    assert rl._session_digest("   ") is None


@pytest.mark.asyncio
async def test_the_rate_limit_address_brake_still_refuses_a_flood():
    """Both limits run: a flood from one peer is still refused on the address, whatever it carries."""
    brake = rl.RateLimiter("rate_limit_refresh")
    for i in range(60):
        # A fresh session every time, so only the address window can refuse.
        assert await brake(_request(f"flood-{i}"), _Response()) is True
    with pytest.raises(Exception):
        await brake(_request("flood-61"), _Response())


def test_the_refresh_route_carries_both_limits():
    """The fix is the mount: dropping either dependency has to fail here."""
    from suspensionlab.backend.api.routes import auth_routes

    route = next(r for r in auth_routes.router.routes if getattr(r, "path", "").endswith("/refresh"))
    mounted = {type(d.call).__name__ for d in route.dependant.dependencies}
    assert {"RateLimiter", "SessionRateLimiter"} <= mounted


def test_the_session_limit_is_not_a_wider_address_window():
    """The auditor's constraint: the fix is the key, not a bigger number on the shared one."""
    from suspensionlab.backend.config import settings

    count, window = rl.parse_rate_limit(settings.rate_limit_refresh)
    assert (count, window) == (60, 60), "the address brake's number must not move"
    session_count, session_window = rl.parse_rate_limit(settings.rate_limit_refresh_session)
    assert session_window == 900, "the session limit is a fifteen-minute window"
    assert session_count <= 10, "one session should not need more than a handful of refreshes"
