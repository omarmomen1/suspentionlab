"""The send layer must be able to use a provider chosen by configuration, and must not lie about it.

Two facts are kept apart on purpose: ACCEPTED (the provider took the request) and DELIVERED (a
mailbox received it). No provider reports delivery on the send call, so a log line that says
"sent" is a claim nobody made. And a refusal - a 429, a 401, a 5xx - has to reach the caller as a
refusal, not be swallowed into a success.
"""
import json
import logging

import pytest

from suspensionlab.backend.config import settings
from suspensionlab.backend.services import email as mail


class _Response:
    def __init__(self, status_code: int, text: str = "{}"):
        self.status_code = status_code
        self.text = text


def _capture_post(monkeypatch, response: _Response):
    calls = []

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None, **kwargs):
            calls.append({"url": url, "json": json, "headers": headers})
            return response

    monkeypatch.setattr(mail.httpx, "AsyncClient", lambda *a, **k: _Client())
    return calls


def _configure(monkeypatch, **values):
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value, raising=False)


@pytest.fixture(autouse=True)
def _not_test_environment(monkeypatch):
    # The TEST short-circuit is real behaviour; these tests are about the send path itself.
    monkeypatch.setattr(settings, "environment", "STAGING", raising=False)


@pytest.mark.asyncio
async def test_the_configured_provider_is_the_one_that_is_called(monkeypatch, caplog):
    _configure(
        monkeypatch,
        email_provider="brevo",
        email_api_url="https://api.brevo.com/v3/smtp/email",
        email_api_key="k-brevo",
        email_api_body="brevo",
    )
    calls = _capture_post(monkeypatch, _Response(201))

    with caplog.at_level(logging.INFO):
        ok = await mail.send_password_reset_email("someone@example.com", "token-123")

    assert ok is True
    assert len(calls) == 1
    assert calls[0]["url"] == "https://api.brevo.com/v3/smtp/email"
    assert calls[0]["headers"].get("api-key") == "k-brevo"
    assert calls[0]["json"]["to"] == [{"email": "someone@example.com"}]
    # The log names the provider, so an operator can tell which one was attempted.
    assert "brevo" in caplog.text.lower()


@pytest.mark.asyncio
async def test_the_generic_provider_uses_the_configured_header(monkeypatch):
    _configure(
        monkeypatch,
        email_provider="generic",
        email_api_url="https://mail.example.test/send",
        email_api_key="k-generic",
        email_api_auth_header="X-Api-Key",
    )
    calls = _capture_post(monkeypatch, _Response(202))

    assert await mail.send_welcome_email("someone@example.com", "user-1") is True
    assert calls[0]["headers"].get("X-Api-Key") == "k-generic"
    assert calls[0]["json"]["subject"] == "Welcome to SuspensionLab PRO"


@pytest.mark.asyncio
async def test_sendgrid_is_still_the_default_and_still_posts_its_own_body(monkeypatch):
    _configure(monkeypatch, email_provider="sendgrid", sendgrid_api_key="SG.test", sendgrid_from_email="from@example.com")
    calls = _capture_post(monkeypatch, _Response(202))

    assert await mail.send_password_reset_email("someone@example.com", "token-123") is True
    assert calls[0]["url"] == "https://api.sendgrid.com/v3/mail/send"
    assert calls[0]["headers"]["Authorization"].startswith("Bearer ")
    assert "personalizations" in calls[0]["json"]


@pytest.mark.asyncio
async def test_a_provider_refusal_is_not_a_success_and_names_the_provider(monkeypatch, caplog):
    _configure(
        monkeypatch,
        email_provider="brevo",
        email_api_url="https://api.brevo.com/v3/smtp/email",
        email_api_key="k-brevo",
    )
    _capture_post(monkeypatch, _Response(429, "rate limited"))

    with caplog.at_level(logging.ERROR):
        ok = await mail.send_password_reset_email("someone@example.com", "token-123")

    assert ok is False, "a 429 was reported as a delivered reset"
    assert "429" in caplog.text
    assert "brevo" in caplog.text.lower()
    assert "not accepted" in caplog.text.lower()


@pytest.mark.asyncio
async def test_acceptance_is_logged_as_acceptance_rather_than_delivery(monkeypatch, caplog):
    _configure(
        monkeypatch,
        email_provider="brevo",
        email_api_url="https://api.brevo.com/v3/smtp/email",
        email_api_key="k-brevo",
    )
    _capture_post(monkeypatch, _Response(201))

    with caplog.at_level(logging.INFO):
        await mail.send_password_reset_email("someone@example.com", "token-123")

    text = caplog.text.lower()
    assert "accepted" in text
    # Nothing may claim a delivery the provider never reported.
    assert "successfully sent" not in text
    assert "delivered" not in text


@pytest.mark.asyncio
async def test_no_configured_key_says_so_and_sends_nothing(monkeypatch, caplog):
    _configure(monkeypatch, email_provider="brevo", email_api_url=None, email_api_key=None)
    calls = _capture_post(monkeypatch, _Response(201))

    with caplog.at_level(logging.ERROR):
        ok = await mail.send_password_reset_email("someone@example.com", "token-123")

    assert ok is False
    assert calls == []
    assert "brevo" in caplog.text.lower()
    assert "not sent" in caplog.text.lower()
