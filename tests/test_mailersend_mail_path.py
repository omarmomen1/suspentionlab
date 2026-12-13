"""MailerSend is the provider that can actually deliver, so it must be the one that is used.

The service has one sender path and two providers. MailerSend wins whenever its key is present,
because the deployment holds a MailerSend key on a verified trial domain and no custom domain.
These tests pin that order, the exact endpoint and headers MailerSend requires, and the refusal
that happens when no key exists at all.
"""
from __future__ import annotations

import logging

import pytest

from suspensionlab.backend.config import Settings, settings
from suspensionlab.backend.services import email as email_service


def test_settings_defines_the_mailersend_fields():
    fields = type(settings).model_fields
    assert "mailersend_api_key" in fields
    assert "mailersend_from_email" in fields
    assert "mailersend_from_name" in fields


def test_default_settings_have_no_mailersend_key():
    assert Settings().mailersend_api_key is None


def test_default_from_sits_on_the_verified_trial_domain():
    """A deployment with only the key set must still send from a domain MailerSend verified."""
    assert Settings().mailersend_from_email.endswith(".mlsender.net")


@pytest.mark.asyncio
async def test_mailersend_wins_when_both_keys_are_present(monkeypatch):
    monkeypatch.setattr(settings, "environment", "PROD")
    monkeypatch.setattr(settings, "mailersend_api_key", "mlsn.test-key")
    monkeypatch.setattr(settings, "sendgrid_api_key", "SG.test-key")

    posted: dict = {}

    class FakeResponse:
        status_code = 202
        text = ""
        headers = {"x-message-id": "6b1f2a740b269bc933162c05"}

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

    sent = await email_service.send_password_reset_email("customer@example.com", "tok-9")

    assert sent is True
    assert posted["url"] == "https://api.mailersend.com/v1/email"
    assert posted["headers"]["Authorization"] == "Bearer mlsn.test-key"
    # MailerSend rejects a request that does not carry this header.
    assert posted["headers"]["X-Requested-With"] == "XMLHttpRequest"
    body = posted["json"]
    assert body["from"]["email"] == settings.mailersend_from_email
    # Sandbox mode accepts exactly one recipient per message.
    assert len(body["to"]) == 1
    assert body["to"][0]["email"] == "customer@example.com"
    assert "/auth/reset?token=tok-9" in body["text"]
    assert "localhost" not in body["text"]


@pytest.mark.asyncio
async def test_rejected_send_reports_false_and_logs_the_reason(monkeypatch, caplog):
    monkeypatch.setattr(settings, "environment", "PROD")
    monkeypatch.setattr(settings, "mailersend_api_key", "mlsn.test-key")
    monkeypatch.setattr(settings, "sendgrid_api_key", None)

    class FakeResponse:
        status_code = 422
        text = "The to field is required. #MS42209"
        headers: dict = {}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None):
            return FakeResponse()

    monkeypatch.setattr(email_service.httpx, "AsyncClient", lambda *a, **k: FakeClient())

    with caplog.at_level(logging.INFO, logger=email_service.__name__):
        sent = await email_service.send_password_reset_email("customer@example.com", "tok-9")

    assert sent is False
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "422" in logged
    assert "MS42209" in logged


@pytest.mark.asyncio
async def test_no_key_at_all_names_both_variables(monkeypatch, caplog):
    monkeypatch.setattr(settings, "environment", "PROD")
    monkeypatch.setattr(settings, "mailersend_api_key", None)
    monkeypatch.setattr(settings, "sendgrid_api_key", None)

    with caplog.at_level(logging.INFO, logger=email_service.__name__):
        sent = await email_service.send_password_reset_email("customer@example.com", "tok-9")

    assert sent is False
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "NOT sent" in logged
    assert "MAILERSEND_API_KEY" in logged
    assert "SENDGRID_API_KEY" in logged
