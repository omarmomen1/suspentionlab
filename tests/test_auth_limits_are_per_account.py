"""The anonymous auth limits are keyed on the account, not the address it came from.

Sixteen different people signing up from one address is a normal morning; sixteen attempts
on one account is an attack. The old shape keyed every anonymous limit on the client address,
and on this deployment the client address the API sees is the studio's, so every visitor
shared one window and the sixteenth auth attempt in a minute was refused for everybody.

These tests pin the replacement: the account limits hold whatever address the request came
from, and the address limits are flood brakes set where a busy morning is invisible.

What they cannot prove without a deploy: whether the studio's forwarded header reaches the
API at all. That is stated in the PR, not asserted here.
"""
from __future__ import annotations

import json

import pytest

from suspensionlab.backend.security import rate_limit as rl


def _request(body: dict | None, peer: str = "10.0.0.5", forwarded: str | None = None):
    headers = [(b"content-type", b"application/json")]
    if forwarded:
        headers.append((b"x-forwarded-for", forwarded.encode()))
    raw = json.dumps(body).encode() if body is not None else b""

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/v1/auth/login",
        "raw_path": b"/api/v1/auth/login",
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


def test_the_parser_understands_a_fifteen_minute_window():
    assert rl.parse_rate_limit("10/15minute") == (10, 900)
    assert rl.parse_rate_limit("5/15minutes") == (5, 900)
    # The units it already understood are unchanged.
    assert rl.parse_rate_limit("15/minute") == (15, 60)
    assert rl.parse_rate_limit("60/hour") == (60, 3600)
    assert rl.parse_rate_limit("2/second") == (2, 1)


@pytest.mark.asyncio
async def test_two_accounts_from_one_address_do_not_share_a_window():
    """The defect: sixteen sign-ups from one address exhausted one window for everybody."""
    limiter = rl.AccountRateLimiter("rate_limit_login_account")
    for _ in range(10):
        assert await limiter(_request({"email": "a@example.com"}), _Response()) is True
    # A different account, same peer, same (absent) forwarded address, is untouched.
    assert await limiter(_request({"email": "b@example.com"}), _Response()) is True


@pytest.mark.asyncio
async def test_one_account_is_limited_whatever_address_it_comes_from():
    """Rotating addresses cannot escape an account limit, which is the property that matters."""
    limiter = rl.AccountRateLimiter("rate_limit_login_account")
    for i in range(10):
        assert await limiter(_request({"email": "target@example.com"}, forwarded=f"203.0.113.{i}"), _Response()) is True
    with pytest.raises(Exception) as refused:
        await limiter(_request({"email": "target@example.com"}, forwarded="198.51.100.7"), _Response())
    assert "Rate limit" in str(refused.value) or refused.value.__class__.__name__ == "RateLimitExceededError"


@pytest.mark.asyncio
async def test_the_address_key_is_normalised_and_case_insensitive():
    limiter = rl.AccountRateLimiter("rate_limit_login_account")
    for _ in range(10):
        assert await limiter(_request({"email": "Case@Example.com"}), _Response()) is True
    with pytest.raises(Exception):
        await limiter(_request({"email": "  case@example.COM  "}), _Response())


@pytest.mark.asyncio
async def test_a_request_with_no_account_is_left_to_the_address_brake():
    """No body, no account: the account limiter must not invent a shared bucket."""
    limiter = rl.AccountRateLimiter("rate_limit_login_account")
    for _ in range(50):
        assert await limiter(_request(None), _Response()) is True


@pytest.mark.asyncio
async def test_sixteen_sign_ups_in_a_minute_are_nowhere_near_the_registration_brake():
    """16 requests against a 60/minute address brake: a modest morning must be invisible."""
    limiter = rl.RateLimiter("rate_limit_register_ip")
    for i in range(16):
        assert await limiter(_request({"email": f"user{i}@example.com"}, peer="10.0.0.5"), _Response()) is True
