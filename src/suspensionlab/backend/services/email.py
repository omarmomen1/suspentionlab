"""Transactional mail behind one interface, with the provider chosen by configuration.

The file used to be SendGrid-shaped: it posted SendGrid's body to api.sendgrid.com with a Bearer
header, in two functions, and gated on the same key. SendGrid's free tier is a trial that needs a
payment method to unlock, so the configured provider was unreachable by price and neither call site
could work whatever key anyone supplied.

Two facts are kept apart on purpose, because confusing them is how a reset gets logged as
delivered when nothing left the building:

  * ACCEPTED - the provider took the request and answered with a success status.
  * DELIVERED - the mail reached a mailbox.

No provider here reports delivery on the send call. Brevo queues past its free cap and then drops,
while still answering success; a 250 from any of them means the same thing. So a send reports
"accepted", the log says exactly that, and nothing in this module claims a delivery it cannot see.

A refusal is a refusal: a 429, a 401 or a 5xx comes back to the caller as not accepted, with the
provider and the status in the log, so the caller's own failure handling sees a real failure.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional, Protocol

import httpx
from pydantic import EmailStr

from suspensionlab.backend.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: Optional[str] = None
    from_name: str = "SuspensionLab PRO"


@dataclass(frozen=True)
class SendOutcome:
    """What actually happened. `accepted` is the provider taking the request, nothing more."""

    accepted: bool
    provider: str
    status_code: Optional[int] = None
    detail: str = ""
    #: False everywhere today: no provider we can reach tells us a mailbox received the mail.
    delivery_confirmed: bool = field(default=False)

    def log_line(self, kind: str, to: str) -> str:
        if self.accepted:
            return (
                f"{kind} email to {to} was accepted by {self.provider} "
                f"(HTTP {self.status_code}); delivery is not confirmed by the provider's answer"
            )
        return (
            f"{kind} email to {to} was NOT accepted by {self.provider} "
            f"(HTTP {self.status_code}): {self.detail or 'no detail returned'}"
        )


class EmailProvider(Protocol):
    name: str

    def configured(self) -> bool: ...

    async def send(self, message: OutgoingEmail) -> SendOutcome: ...


class SendGridProvider:
    """The existing provider, unchanged in what it posts."""

    name = "sendgrid"
    url = "https://api.sendgrid.com/v3/mail/send"

    def configured(self) -> bool:
        return bool(getattr(settings, "sendgrid_api_key", None))

    def _payload(self, message: OutgoingEmail) -> dict:
        content = [{"type": "text/plain", "value": message.text}]
        if message.html:
            content.append({"type": "text/html", "value": message.html})
        return {
            "personalizations": [{"to": [{"email": message.to}]}],
            "from": {"email": settings.sendgrid_from_email, "name": message.from_name},
            "subject": message.subject,
            "content": content,
        }

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {settings.sendgrid_api_key}",
            "Content-Type": "application/json",
        }

    async def send(self, message: OutgoingEmail) -> SendOutcome:
        return await _post_json(self, self.url, self._payload(message), self._headers())


class HttpApiProvider:
    """Any provider that takes a JSON body over HTTPS with a key in a header.

    Brevo (https://api.brevo.com/v3/smtp/email, header `api-key`) and Mailjet
    (https://api.mailjet.com/v3.1/send, Basic auth with key and secret) both fit with the URL, the
    auth shape and the header name set in configuration. The body shape is the one both accept:
    sender, to, subject, and the text and html parts under the names in `body_style`.
    """

    def __init__(
        self,
        name: str,
        url: Optional[str],
        api_key: Optional[str],
        from_email: Optional[str],
        auth_style: str = "header",
        auth_header: str = "api-key",
        api_secret: Optional[str] = None,
        body_style: str = "generic",
    ) -> None:
        self.name = name
        self.url = url
        self.api_key = api_key
        self.api_secret = api_secret
        self.from_email = from_email
        self.auth_style = (auth_style or "header").lower()
        self.auth_header = auth_header or "api-key"
        self.body_style = (body_style or "generic").lower()

    def configured(self) -> bool:
        if not (self.url and self.api_key):
            return False
        if self.auth_style == "basic":
            return bool(self.api_secret)
        return True

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.auth_style == "basic":
            # Mailjet's v3.1 API takes key and secret as Basic credentials.
            import base64

            token = base64.b64encode(f"{self.api_key}:{self.api_secret}".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
        else:
            headers[self.auth_header] = str(self.api_key)
        return headers

    def _payload(self, message: OutgoingEmail) -> dict:
        sender = self.from_email or settings.sendgrid_from_email
        if self.body_style == "brevo":
            body = {
                "sender": {"email": sender, "name": message.from_name},
                "to": [{"email": message.to}],
                "subject": message.subject,
                "textContent": message.text,
            }
            if message.html:
                body["htmlContent"] = message.html
            return body
        return {
            "from": {"email": sender, "name": message.from_name},
            "to": [{"email": message.to}],
            "subject": message.subject,
            "text": message.text,
            "html": message.html or message.text,
        }

    async def send(self, message: OutgoingEmail) -> SendOutcome:
        if not self.url:
            return SendOutcome(accepted=False, provider=self.name, detail="no endpoint configured")
        return await _post_json(self, self.url, self._payload(message), self._headers())


async def _post_json(provider, url: str, payload: dict, headers: dict) -> SendOutcome:
    """POST and turn the answer into an outcome, without swallowing a refusal."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, json=payload, headers=headers)
    except Exception as exc:  # network, DNS, timeout: no answer is not an acceptance
        return SendOutcome(
            accepted=False, provider=provider.name, detail=f"{type(exc).__name__}: {exc}"
        )

    if 200 <= response.status_code < 300:
        return SendOutcome(accepted=True, provider=provider.name, status_code=response.status_code)
    return SendOutcome(
        accepted=False,
        provider=provider.name,
        status_code=response.status_code,
        detail=(response.text or "")[:300],
    )


def get_provider() -> EmailProvider:
    """The provider the deployment is configured for, named so the logs can say which it was."""
    choice = (getattr(settings, "email_provider", "") or "sendgrid").strip().lower()
    if choice == "sendgrid":
        return SendGridProvider()
    body_style = "brevo" if choice == "brevo" else (getattr(settings, "email_api_body", "") or "generic")
    return HttpApiProvider(
        name=choice,
        url=getattr(settings, "email_api_url", None),
        api_key=getattr(settings, "email_api_key", None),
        api_secret=getattr(settings, "email_api_secret", None),
        from_email=getattr(settings, "email_api_from_email", None),
        auth_style=getattr(settings, "email_api_auth", "header") or "header",
        auth_header=getattr(settings, "email_api_auth_header", "api-key") or "api-key",
        body_style=body_style,
    )


def mail_is_configured() -> bool:
    """True only when the configured provider has what it needs, so a caller can say what it could not do."""
    return get_provider().configured()


def _refuse_unsent(kind: str, email: EmailStr) -> bool:
    """A send that cannot happen must not read as one that did."""
    provider = get_provider()
    needs = (
        "SENDGRID_API_KEY"
        if provider.name == "sendgrid"
        else "EMAIL_API_URL and EMAIL_API_KEY"
    )
    logger.error(
        "%s email to %s was NOT sent: the configured provider (%s) is missing its key or "
        "endpoint (%s). No transactional mail can be delivered until it is configured.",
        kind,
        email,
        provider.name,
        needs,
    )
    return False


async def _send(kind: str, message: OutgoingEmail) -> bool:
    """Send through the configured provider and say which fact the log knows."""
    if settings.environment == "TEST":
        logger.info("TEST environment: not sending %s email to %s", kind.lower(), message.to)
        return True
    if not mail_is_configured():
        return _refuse_unsent(kind, message.to)

    outcome = await get_provider().send(message)
    if outcome.accepted:
        logger.info(outcome.log_line(kind, message.to))
        return True
    logger.error(outcome.log_line(kind, message.to))
    return False


async def send_welcome_email(email: EmailStr, user_id: str):
    """Sends a welcome email to newly registered PRO users."""
    return await _send(
        "Welcome",
        OutgoingEmail(
            to=str(email),
            subject="Welcome to SuspensionLab PRO",
            text="Your high-performance physics environment is ready.",
        ),
    )


async def send_password_reset_email(email: EmailStr, reset_token: str):
    """Sends a password reset email through the configured provider."""
    reset_link = f"{settings.app_base_url}/auth/reset?token={reset_token}"
    return await _send(
        "Password reset",
        OutgoingEmail(
            to=str(email),
            subject="Password Reset Request",
            text=f"Click here to reset your password: {reset_link}",
            from_name="SuspensionLab PRO Support",
        ),
    )
