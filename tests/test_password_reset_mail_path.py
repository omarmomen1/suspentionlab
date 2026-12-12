"""A reset that cannot be delivered must not report that it was.

The 500 on /auth/forgot-password was an AttributeError: services/email.py read
settings.sendgrid_api_key, which Settings never defined, before any try block. For an address
that did not exist the handler returned 200 before reaching it, which is exactly the 500/200
split observed on the deployed build.

The second half is the defect that outlived the crash: with no provider key the service logged
"Mocking password reset email" and returned True, so a reset answered 200 and sent nothing.
"""
from __future__ import annotations

import logging

import pytest

from suspensionlab.backend.config import Settings, settings
from suspensionlab.backend.services import email as email_service


def test_settings_defines_the_mail_fields():
    """The AttributeError cannot come back: both names are real fields."""
    fields = type(settings).model_fields
    assert "sendgrid_api_key" in fields
    assert "sendgrid_from_email" in fields


def test_default_settings_have_no_provider_key():
    """A fresh Settings carries no key, which is what the deployed service looks like."""
    assert Settings().sendgrid_api_key is None


@pytest.mark.asyncio
async def test_missing_key_returns_false_and_says_it_did_not_send(monkeypatch, caplog):
    monkeypatch.setattr(settings, "environment", "PROD")
    monkeypatch.setattr(settings, "sendgrid_api_key", None)

    with caplog.at_level(logging.INFO, logger=email_service.__name__):
        sent = await email_service.send_password_reset_email("audit.handling.20261210@example.com", "tok")

    assert sent is False
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "NOT sent" in logged
    assert "SENDGRID_API_KEY" in logged
    # The old lie: a line claiming the mail was mocked, on a service that has no mock path.
    assert "Mocking password reset email" not in logged


@pytest.mark.asyncio
async def test_configured_key_posts_the_link_to_the_frontend(monkeypatch):
    monkeypatch.setattr(settings, "environment", "PROD")
    monkeypatch.setattr(settings, "sendgrid_api_key", "SG.test-key")
    monkeypatch.setattr(settings, "app_base_url", "https://studio.example")

    posted: dict = {}

    class FakeResponse:
        status_code = 202

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None):
            posted["url"] = url
            posted["json"] = json
            posted["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(email_service.httpx, "AsyncClient", lambda *a, **k: FakeClient())

    sent = await email_service.send_password_reset_email("audit.handling.20261210@example.com", "tok-123")

    assert sent is True
    assert posted["url"].startswith("https://api.sendgrid.com")
    body = posted["json"]["content"][0]["value"]
    # The link must point at the frontend the user actually has, not at localhost.
    assert "https://studio.example/auth/reset?token=tok-123" in body
    assert "localhost" not in body


def test_app_base_url_default_is_the_deployed_frontend():
    """A reset link built from the default must reach the deployed studio, not a laptop."""
    assert Settings().app_base_url.startswith("https://")
    assert "localhost" not in Settings().app_base_url
