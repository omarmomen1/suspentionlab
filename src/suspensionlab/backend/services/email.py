import logging
import httpx
from pydantic import EmailStr
from suspensionlab.backend.config import settings

logger = logging.getLogger(__name__)

def mail_is_configured() -> bool:
    """True only when a provider key exists, so a caller can say what it could not do."""
    return bool(settings.sendgrid_api_key)


def _refuse_unsent(kind: str, email: EmailStr) -> bool:
    """A send that cannot happen must not read as one that did.

    With no provider key the message is not sent. It used to be logged at INFO as "Mocking ..."
    and reported as success, which meant a password reset answered 200 while nothing left the
    building. Nothing else in this module can deliver mail, so the honest answer is False and an
    error line that names the missing variable.
    """
    logger.error(
        "%s email to %s was NOT sent: SENDGRID_API_KEY is not set on this service. "
        "No transactional mail can be delivered until a provider key is configured.",
        kind,
        email,
    )
    return False


async def send_welcome_email(email: EmailStr, user_id: str):
    """
    Sends a welcome email to newly registered PRO users via SendGrid API.
    """
    if settings.environment == "TEST":
        logger.info("TEST environment: not sending welcome email to %s (user: %s)", email, user_id)
        return True
    if not mail_is_configured():
        return _refuse_unsent("Welcome", email)

    url = "https://api.sendgrid.com/v3/mail/send"
    headers = {
        "Authorization": f"Bearer {settings.sendgrid_api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "personalizations": [{"to": [{"email": email}]}],
        "from": {"email": settings.sendgrid_from_email, "name": "SuspensionLab PRO"},
        "subject": "Welcome to SuspensionLab PRO",
        "content": [{"type": "text/plain", "value": "Your high-performance physics environment is ready."}]
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            logger.info(f"Welcome email successfully sent to {email}")
            return True
    except Exception as e:
        logger.error(f"Failed to send email to {email}: {str(e)}")
        # We don't raise here to prevent blocking the user flow on an email error
        return False

async def send_password_reset_email(email: EmailStr, reset_token: str):
    """
    Sends a password reset email via SendGrid API.
    """
    if settings.environment == "TEST":
        logger.info("TEST environment: not sending password reset email to %s", email)
        return True
    if not mail_is_configured():
        return _refuse_unsent("Password reset", email)

    reset_link = f"{settings.app_base_url}/auth/reset?token={reset_token}"
    url = "https://api.sendgrid.com/v3/mail/send"
    headers = {
        "Authorization": f"Bearer {settings.sendgrid_api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "personalizations": [{"to": [{"email": email}]}],
        "from": {"email": settings.sendgrid_from_email, "name": "SuspensionLab PRO Support"},
        "subject": "Password Reset Request",
        "content": [{"type": "text/plain", "value": f"Click here to reset your password: {reset_link}"}]
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            logger.info(f"Password reset email successfully sent to {email}")
            return True
    except Exception as e:
        logger.error(f"Failed to send reset email to {email}: {str(e)}")
        return False
