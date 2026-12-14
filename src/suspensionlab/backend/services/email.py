import logging
import httpx
from pydantic import EmailStr
from suspensionlab.backend.config import settings

logger = logging.getLogger(__name__)

MAILERSEND_ENDPOINT = "https://api.mailersend.com/v1/email"
SENDGRID_ENDPOINT = "https://api.sendgrid.com/v3/mail/send"


def _active_provider() -> str | None:
    """Which provider can actually deliver, MailerSend first.

    MailerSend is preferred because it is the one with a key and a verified sender on the trial
    domain. SendGrid stays supported so an existing key keeps working unchanged.
    """
    if settings.mailersend_api_key:
        return "mailersend"
    if settings.sendgrid_api_key:
        return "sendgrid"
    return None


def mail_is_configured() -> bool:
    """True only when a provider key exists, so a caller can say what it could not do."""
    return _active_provider() is not None


def _refuse_unsent(kind: str, email: EmailStr) -> bool:
    """A send that cannot happen must not read as one that did.

    With no provider key the message is not sent. It used to be logged at INFO as "Mocking ..."
    and reported as success, which meant a password reset answered 200 while nothing left the
    building. Nothing else in this module can deliver mail, so the honest answer is False and an
    error line that names the missing variables.
    """
    logger.error(
        "%s email to %s was NOT sent: neither MAILERSEND_API_KEY nor SENDGRID_API_KEY is set on "
        "this service. No transactional mail can be delivered until a provider key is configured.",
        kind,
        email,
    )
    return False


async def _send_via_mailersend(subject: str, text: str, email: EmailStr, from_name: str) -> bool:
    """One message through MailerSend's HTTPS API. Sandbox accepts a single recipient per email."""
    headers = {
        "Authorization": f"Bearer {settings.mailersend_api_key}",
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    payload = {
        "from": {"email": settings.mailersend_from_email, "name": from_name},
        "to": [{"email": email}],
        "subject": subject,
        "text": text,
    }
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(MAILERSEND_ENDPOINT, json=payload, headers=headers)
            if response.status_code >= 400:
                logger.error(
                    "MailerSend rejected mail to %s: HTTP %s %s",
                    email,
                    response.status_code,
                    response.text[:300],
                )
                return False
            logger.info(
                "MailerSend accepted mail to %s (message id %s)",
                email,
                response.headers.get("x-message-id", "unknown"),
            )
            return True
    except Exception as e:
        logger.error(f"Failed to send email to {email} via MailerSend: {str(e)}")
        return False


async def _send_via_sendgrid(subject: str, text: str, email: EmailStr, from_name: str) -> bool:
    """One message through SendGrid's v3 API, kept for deployments that already hold a key."""
    headers = {
        "Authorization": f"Bearer {settings.sendgrid_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "personalizations": [{"to": [{"email": email}]}],
        "from": {"email": settings.sendgrid_from_email, "name": from_name},
        "subject": subject,
        "content": [{"type": "text/plain", "value": text}],
    }
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(SENDGRID_ENDPOINT, json=payload, headers=headers)
            response.raise_for_status()
            logger.info(f"Email successfully sent to {email} via SendGrid")
            return True
    except Exception as e:
        logger.error(f"Failed to send email to {email} via SendGrid: {str(e)}")
        return False


async def _deliver(kind: str, subject: str, text: str, email: EmailStr, from_name: str) -> bool:
    """Shared path: honour TEST, refuse when unconfigured, then use whichever provider is set."""
    if settings.environment == "TEST":
        logger.info("TEST environment: not sending %s email to %s", kind, email)
        return True
    provider = _active_provider()
    if provider is None:
        return _refuse_unsent(kind, email)
    if provider == "mailersend":
        return await _send_via_mailersend(subject, text, email, from_name)
    return await _send_via_sendgrid(subject, text, email, from_name)


async def send_welcome_email(email: EmailStr, user_id: str):
    """
    Sends a welcome email to newly registered PRO users.
    """
    return await _deliver(
        "Welcome",
        "Welcome to SuspensionLab PRO",
        "Your high-performance physics environment is ready.",
        email,
        "SuspensionLab PRO",
    )


async def send_password_reset_email(email: EmailStr, reset_token: str):
    """
    Sends a password reset email with a link back to the frontend.
    """
    reset_link = f"{settings.app_base_url}/auth/reset?token={reset_token}"
    return await _deliver(
        "Password reset",
        "Password Reset Request",
        f"Click here to reset your password: {reset_link}",
        email,
        "SuspensionLab PRO Support",
    )
