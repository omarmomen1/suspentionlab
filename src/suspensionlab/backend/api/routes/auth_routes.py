"""
backend/api/routes/auth_routes.py
Register, login, me, and logout endpoints.
"""
from __future__ import annotations

import os
import hashlib
import secrets
import uuid
import json
import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, APIRouter, Depends, HTTPException, status, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    create_password_reset_token,
    decode_password_reset_token,
)
from suspensionlab.backend.database.models.user_session import UserSession
from suspensionlab.backend.core.redis_client import get_async_redis_conn
from suspensionlab.backend.security.auth import _effective_user_plan
from suspensionlab.shared.models import PlanTier

from suspensionlab.backend.security.jwt_utils import TokenRevocationRegistry, is_jti_revoked
from suspensionlab.backend.security.rate_limit import RateLimiter, AccountRateLimiter, SessionRateLimiter
from suspensionlab.backend.security.permissions import Permission, get_role_permissions
from suspensionlab.backend.config import settings

import logging

logger = logging.getLogger(__name__)

from suspensionlab.backend.security.logging_config import request_id_ctx


router = APIRouter(prefix="/auth", tags=["auth"])

async def _blacklist_jti(payload: dict, reason: str = "logout"):
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti or not exp: return
    TokenRevocationRegistry.revoke_jti(jti)
    # Pass B: durable DB record so revocation survives Redis loss.
    durable = True
    try:
        from suspensionlab.backend.security.jwt_utils import record_revoked_jti
        await record_revoked_jti(jti, exp, reason)
    except Exception as exc:
        # Not silent: the in-process registry still refuses this jti on this worker, and Redis
        # covers the rest when it is configured, but neither survives a restart, so the loss is
        # logged. Where a page's promise depends on the durable record, the caller does not use
        # this helper as its only guard: the password-change cut-off is a separate marker row
        # whose write is not caught, and the refresh path reads it too.
        durable = False
        logger.warning(
            "durable revocation for jti %s (%s) failed; only the in-process registry and any "
            "live Redis hold it: %s",
            jti,
            reason,
            exc,
        )
    now = datetime.now(timezone.utc).timestamp()
    ttl = int(exp - now)
    if ttl > 0:
        val = json.dumps({"jti": jti, "user_id": payload.get("sub"), "exp": exp, "reason": reason, "revoked_at": now})
        try:
            async_redis = get_async_redis_conn()
            if async_redis:
                await async_redis.setex(f"revoked:{jti}", ttl, val)
        except Exception:
            pass  # Handle redis failure gracefully
    return durable

async def _is_revoked(jti: str) -> bool:
    # Four doors ask this question (verify, refresh, /auth/me, logout). An unreadable
    # revocation store is not a "no": it refuses with its own code so a client
    # re-authenticates instead of retrying against a store that cannot answer.
    from suspensionlab.backend.security.jwt_utils import RevocationStateUnavailable
    try:
        return await is_jti_revoked(jti)
    except RevocationStateUnavailable as exc:
        logger.critical("Revocation state unavailable; refusing token. %s", exc)
        from suspensionlab.backend.core.errors import AuthenticationError
        raise AuthenticationError(
            "Your session could not be verified because the revocation store is "
            "unavailable. Sign in again.",
            code="revocation_state_unavailable",
        ) from exc


# Wave 58: benign-replay grace. A refresh token that was ROTATED (not logged out, not revoked)
# within the last few seconds may be replayed by a concurrent caller that shares the same cookie
# jar (second tab, retry race). That replay is answered 200 with NO new credentials and NO
# Set-Cookie, and it does not wipe sessions; the caller retries with the cookies the first request
# already rotated. Outside the grace window replay detection is exactly as strict as before.
# The mark lives in process memory and, best effort, in Redis; if neither can say "recently
# rotated" the strict path runs (fail closed).
REFRESH_REPLAY_GRACE_SECONDS = max(0, min(10, int((os.getenv("REFRESH_REPLAY_GRACE_SECONDS") or "").strip() or "5")))
_ROTATED_AT: dict[str, float] = {}


async def _mark_rotated(jti: str | None) -> None:
    if not jti or REFRESH_REPLAY_GRACE_SECONDS <= 0:
        return
    now = datetime.now(timezone.utc).timestamp()
    for k in [k for k, t in _ROTATED_AT.items() if now - t > REFRESH_REPLAY_GRACE_SECONDS]:
        _ROTATED_AT.pop(k, None)
    _ROTATED_AT[jti] = now
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        async_redis = get_async_redis_conn()
        if async_redis:
            await async_redis.setex(f"rotated:{jti}", REFRESH_REPLAY_GRACE_SECONDS, "1")
    except Exception:
        pass


async def _recently_rotated(jti: str | None) -> bool:
    if not jti or REFRESH_REPLAY_GRACE_SECONDS <= 0:
        return False
    t = _ROTATED_AT.get(jti)
    if t is not None and datetime.now(timezone.utc).timestamp() - t <= REFRESH_REPLAY_GRACE_SECONDS:
        return True
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        async_redis = get_async_redis_conn()
        if async_redis:
            return (await async_redis.get(f"rotated:{jti}")) is not None
    except Exception:
        pass
    return False


# ─── Schemas ─────────────────────────────────────────────────────────────────

class AuthResponse(BaseModel):
    token: str
    refresh_token: str
    user_id: str
    email: str
    name: str
    plan: str
    onboarding_complete: bool
    is_trial: bool = False
    trial_status: str | None = None
    trial_expires_at: str | None = None
    redirect_url: str = "/quarter-car"

class RefreshRequest(BaseModel):
    # Optional: the browser is cookie-only and sends no body (older bundles sent `{}`).
    # While this field was required, FastAPI rejected that body with 422 BEFORE the
    # handler ran, so the sl_refresh_token cookie fallback below was unreachable and
    # every browser refresh failed — surfacing as "Session expired" on a healthy
    # session while nothing rotated or revoked (F26).
    refresh_token: str | None = None

@router.post(
    "/refresh",
    dependencies=[
        Depends(RateLimiter("rate_limit_refresh")),
        Depends(SessionRateLimiter("rate_limit_refresh_session")),
    ],
)
async def refresh_token_endpoint(
    request: Request,
    response: Response,
    req: RefreshRequest = None,
    db: AsyncSession = Depends(get_db_dependency)
):
    refresh_token = req.refresh_token if (req and req.refresh_token) else request.cookies.get("sl_refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token missing.")
        
    payload = decode_refresh_token(refresh_token)
    if not payload:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired.")
        
    # A password change ends sessions two ways: the per-jti blacklist, and one durable marker row
    # per account. The refresh token has to answer to both. Before this, refresh checked only the
    # blacklist, so a lost blacklist write left a pre-change refresh token able to mint a brand-new
    # access token - one minted after the cut-off, which the cut-off could not refuse.
    from suspensionlab.backend.security.jwt_utils import (
        RevocationStateUnavailable,
        revocation_state,
    )

    try:
        _jti_revoked, _cutoff_at = await revocation_state(
            payload.get("jti"), payload.get("sub"), db=db
        )
    except RevocationStateUnavailable as exc:
        logger.critical("Revocation state unavailable; refusing refresh. %s", exc)
        raise HTTPException(
            status_code=401,
            detail=(
                "Your session could not be verified because the revocation store is "
                "unavailable. Sign in again."
            ),
        ) from exc
    # A refresh token minted before refresh tokens carried `iat` has no issue time, and its exp is
    # seven days out, so the access-token fallback would read it as issued in the future. Missing
    # iat is treated as "issued before any cut-off": the safe direction, and it only bites after a
    # password change, which is exactly when a stale refresh token must not work.
    _refresh_issued_at = payload.get("iat")
    _refresh_cut_off = _cutoff_at is not None and (
        _refresh_issued_at is None or int(float(_refresh_issued_at)) <= int(_cutoff_at)
    )
    if _jti_revoked or _refresh_cut_off:
        if not _refresh_cut_off and await _recently_rotated(payload.get("jti")):
            # Benign concurrent replay inside the grace window: no credentials issued, no wipe.
            response.status_code = 200
            return {"status": "already_rotated"}
        # Reuse detection: revoke all sessions if an already-rotated refresh token is replayed
        if db and payload.get("sub"):
            try:
                from sqlalchemy import delete
                uid = uuid.UUID(str(payload["sub"]))
                await db.execute(delete(UserSession).where(UserSession.user_id == uid))
                await db.commit()
            except Exception:
                await db.rollback()
        raise HTTPException(status_code=401, detail="Refresh token has been revoked.")

    # Load live user record so deleted users are rejected and plan/email reflect DB state
    try:
        user_uuid = uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid token subject.")

    user_res = await db.execute(
        select(User).where(User.id == user_uuid, User.deleted_at.is_(None))
    )
    user: User | None = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="Account does not exist or has been deactivated.")

    if user.plan == PlanTier.PRO and user.trial_ends_at:
        trial_end = user.trial_ends_at
        if trial_end.tzinfo is None:
            trial_end = trial_end.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > trial_end:
            user.plan = PlanTier.FREE
            await db.commit()
            await db.refresh(user)

    # Rotate: Blacklist old refresh token
    await _blacklist_jti(payload, reason="rotation")
    await _mark_rotated(payload.get("jti"))

    if db:
        from sqlalchemy import delete
        await db.execute(delete(UserSession).where(UserSession.jti == payload.get("jti")))
        await db.commit()
    new_access_token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "plan": user.plan,
    })
    # The login flow's cookie shape travels with the refresh token, because the browser does not
    # send a cookie's Max-Age back: the server cannot otherwise tell a session cookie from a
    # seven-day one. SAML and SSO issue the long-lived shape and stamp "flow": "persistent"; the
    # email, second-login and trial flows issue session cookies and stamp nothing. A token minted
    # before this claim existed carries none and is treated as the session shape, so a refresh
    # can never lengthen a cookie that was meant to die with the browser.
    carried_flow = payload.get("flow")
    new_refresh_claims = {
        "sub": str(user.id),
        "email": user.email,
        "plan": user.plan,
    }
    if carried_flow:
        new_refresh_claims["flow"] = carried_flow
    new_refresh_token = create_refresh_token(new_refresh_claims)
    
    new_payload = decode_refresh_token(new_refresh_token)
    if new_payload:
        from user_agents import parse
        ua = request.headers.get("User-Agent", "Unknown")
        parsed_ua = parse(ua)
        user_agent_str = f"{parsed_ua.browser.family} on {parsed_ua.os.family}"
        device_type = "Mobile" if parsed_ua.is_mobile else ("Tablet" if parsed_ua.is_tablet else "Desktop")
        
        session = UserSession(
            user_id=uuid.UUID(payload["sub"]),
            jti=new_payload["jti"],
            user_agent=user_agent_str,
            ip_address=request.client.host if request.client else None,
            device_type=device_type,
            expires_at=datetime.fromtimestamp(new_payload["exp"], tz=timezone.utc).replace(tzinfo=None)
        )
        if db:
            db.add(session)
            await db.commit()
    
    is_secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" or (settings.environment == "PROD")
    response.set_cookie(key="sl_token", value=new_access_token, httponly=True, samesite="lax", secure=is_secure, path="/")
    response.set_cookie(key="sl_refresh_token", value=new_refresh_token, httponly=True, samesite="lax", secure=is_secure, path="/")
    
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, samesite="lax", secure=is_secure, path="/")
    
    # Renew the readable hint with the tokens it hints about, in the shape the login gave it.
    # Without this the hint expired while the session behind it was still valid, and a
    # signed-in visitor was shown the login form instead of being bounced away from it.
    authed_max_age = 60 * 60 * 24 * 7 if carried_flow == "persistent" else None
    response.set_cookie(
        key="sl_authed",
        value="true",
        httponly=False,
        samesite="lax",
        secure=is_secure,
        path="/",
        max_age=authed_max_age,
    )

    return {"token": new_access_token, "refresh_token": new_refresh_token}

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    name: str = ""

    @field_validator("password")
    def password_complexity(cls, v):
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        import string
        if not any(c in string.punctuation for c in v):
            raise ValueError("Password must contain at least one special character")
        return v

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class UserMeResponse(BaseModel):
    user_id: str
    email: str
    name: str
    plan: str
    onboarding_complete: bool
    created_at: str
    team_id: str | None = None
    team_role: str | None = None
    org_role: str | None = None
    organization_id: str | None = None
    is_admin: bool = False
    is_trial: bool = False
    trial_status: str | None = None
    trial_expires_at: str | None = None
    redirect_url: str = "/quarter-car"
    permissions: list[str] = Field(default_factory=list)

# /set-cookie and /clear-cookie are no longer needed as login/logout set headers natively
@router.post("/clear-cookie")
async def clear_cookie(request: Request, response: Response, db: AsyncSession = Depends(get_db_dependency)):
    # Try to revoke the current refresh token
    rt = request.cookies.get("sl_refresh_token")
    if rt:
        payload = decode_refresh_token(rt)
        if payload:
            await _blacklist_jti(payload, reason="logout")
            from sqlalchemy import delete
            await db.execute(delete(UserSession).where(UserSession.jti == payload.get("jti")))
            await db.commit()
            
    # Also revoke access token if present
    at = request.cookies.get("sl_token")
    if at:
        payload = decode_access_token(at)
        if payload:
            await _blacklist_jti(payload, reason="logout")

    response.delete_cookie("sl_token", path="/")
    response.delete_cookie("sl_refresh_token", path="/")
    response.delete_cookie("sl_authed", path="/")
    response.delete_cookie("csrf_token", path="/")
    return {"status": "ok"}

async def _deliver_password_reset(email: str, user_id: str, request_id: str) -> None:
    """Mint the token and send the mail off the response path.

    The request id is captured by the caller and passed in rather than read from the context
    here: a background task does not necessarily inherit the request's context, and the id has to
    be in the message text, not only in the log envelope, or an operator grepping the message
    misses the line and reads None.
    """
    from datetime import timedelta

    from suspensionlab.backend.services.email import send_password_reset_email

    reset_token = create_password_reset_token(user_id, expires_delta=timedelta(hours=1))
    delivered = await send_password_reset_email(email, reset_token)
    if not delivered:
        # Loud here, silent to the caller: the response is the same whether or not this fires.
        logger.error(
            "password reset for user %s was NOT delivered (request_id=%s): "
            "transactional mail is not configured on this service",
            user_id,
            request_id,
        )


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=12, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=12, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


@router.post("/forgot-password", dependencies=[Depends(RateLimiter("rate_limit_auth_ip")), Depends(AccountRateLimiter("rate_limit_reset_account"))])
async def forgot_password(
    req: ForgotPasswordRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db_dependency),
):
    """Generate a signed, time-limited reset token and send via email.

    One identical answer on every path: found or not, delivered or not. The response must not
    distinguish an address that has an account from one that does not, and it must not report a
    delivery that did not happen - the failure is recorded in the log with the request id, where
    an operator can see it and the caller cannot.

    The token and the send happen in a background task, not on the response path. Minting a token
    and attempting a send cost time that only the matched path pays, and a clock is an oracle too:
    measured on the deployed build, a real address answered in 751 ms and a non-existent one in
    21 ms. After the lookup both paths do the same work before they return.
    """
    request_id = request_id_ctx.get()
    result = await db.execute(
        select(User).where(User.email == req.email.lower(), User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()

    if user:
        background.add_task(_deliver_password_reset, user.email, str(user.id), request_id)
    return {"status": "ok", "message": "If an account with that email exists, a reset link has been sent."}


@router.post("/reset-password", dependencies=[Depends(RateLimiter("rate_limit_auth_ip")), Depends(AccountRateLimiter("rate_limit_reset_account", field="token"))])
async def reset_password(req: ResetPasswordRequest, db: AsyncSession = Depends(get_db_dependency)):
    """Consume reset token, update password, and revoke all existing sessions."""
    payload = decode_password_reset_token(req.token)
    if not payload:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")

    if await _is_revoked(payload.get("jti")):
        raise HTTPException(status_code=400, detail="Reset token has already been used.")

    import uuid as _uuid
    try:
        user_uuid = _uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError):
        raise HTTPException(status_code=400, detail="Invalid token subject.")

    result = await db.execute(
        select(User).where(User.id == user_uuid, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    loop = asyncio.get_running_loop()
    user.password_hash = await loop.run_in_executor(None, hash_password, req.new_password)

    # The same cut-off a password change records: a reset ends every token this account holds,
    # and an access token issued before it is not in any session row to be blacklisted.
    from suspensionlab.backend.security.jwt_utils import record_user_token_cutoff
    await record_user_token_cutoff(str(user.id), reason="password_reset", db=db)

    # Invalidate every active session and blacklist their JTIs upon password reset
    from sqlalchemy import delete
    sessions_res = await db.execute(select(UserSession).where(UserSession.user_id == user.id))
    for sess in sessions_res.scalars().all():
        if getattr(sess, "jti", None):
            await _blacklist_jti({"jti": sess.jti, "exp": payload.get("exp")}, reason="password_reset_session_invalidation")
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await db.commit()

    await _blacklist_jti(payload, reason="password_reset_used")
    return {"status": "ok"}

@router.post("/change-password", dependencies=[Depends(RateLimiter("rate_limit_login"))])
async def change_password(
    request: Request,
    req: ChangePasswordRequest,
    db: AsyncSession = Depends(get_db_dependency),
):
    """Change the signed-in account's password and end every session that predates it.

    The sessions are revoked the same way reset-password revokes them, and for the same reason:
    every UserSession row for the user is deleted and each JTI is written to the durable
    revocation table, which the auth check consults after the in-memory registry and Redis. A
    change-password that left old tokens alive would leave whoever holds the previous password
    signed in for the rest of the access-token lifetime, which is the whole point of changing it.

    The current password is required, so a stolen access token alone cannot lock the owner out.
    """
    from suspensionlab.backend.security.jwt_utils import decode_access_token_with_reason
    from suspensionlab.backend.core.errors import AuthenticationError

    auth_header = request.headers.get("Authorization", "")
    token = None
    if auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
    else:
        token = request.cookies.get("sl_token")
    if not token:
        raise AuthenticationError(
            "Missing or invalid Authorization header or cookie.", code="auth_required"
        )
    payload, refusal = decode_access_token_with_reason(token)
    if not payload:
        if refusal == "expired":
            raise AuthenticationError("Token has expired. Sign in again.", code="token_expired")
        raise AuthenticationError("Token is invalid or expired.", code="token_invalid")
    if await _is_revoked(payload.get("jti")):
        raise AuthenticationError("Token has been revoked.", code="token_revoked")

    import uuid as _uuid
    try:
        user_uuid = _uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid token subject.")

    result = await db.execute(
        select(User).where(User.id == user_uuid, User.deleted_at.is_(None))
    )
    user: User | None = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    loop = asyncio.get_running_loop()
    is_valid, _needs_rehash = await loop.run_in_executor(
        None, verify_password, req.current_password, user.password_hash
    )
    if not is_valid:
        # Authenticated caller, so this is not an enumeration answer: it says the current
        # password did not match, and nothing about the account.
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    user.password_hash = await loop.run_in_executor(None, hash_password, req.new_password)

    # Cut off every access token this account already holds. Access tokens are not stored, so
    # there is nothing to enumerate: the marker is compared against each token's issue time on
    # every request, on every worker, without Redis.
    from suspensionlab.backend.security.jwt_utils import record_user_token_cutoff
    await record_user_token_cutoff(str(user.id), reason="password_change", db=db)

    # End the session this request is using. Its access token is not in any UserSession row,
    # because those hold refresh JTIs, so without this line the browser that made the change
    # stays signed in until its access token expires, which is up to ACCESS_TOKEN_EXPIRE_MINUTES
    # (24 hours by default). That is the session the page promises to end "including this one".
    await _blacklist_jti(payload, reason="password_change_current_session")

    # Same revocation as reset-password: delete every session row and record each JTI durably.
    # The expiry recorded for each row is the session's own, not the access token's: a refresh
    # token lives for days and the access token for hours, so passing the access token's exp
    # wrote a durable revocation that expired early and let the refresh token work again.
    from sqlalchemy import delete
    sessions_res = await db.execute(select(UserSession).where(UserSession.user_id == user.id))
    for sess in sessions_res.scalars().all():
        if getattr(sess, "jti", None):
            session_exp = getattr(sess, "expires_at", None)
            if session_exp is not None and session_exp.tzinfo is None:
                session_exp = session_exp.replace(tzinfo=timezone.utc)
            await _blacklist_jti(
                {
                    "jti": sess.jti,
                    "exp": session_exp.timestamp() if session_exp else payload.get("exp"),
                },
                reason="password_change_session_invalidation",
            )
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await db.commit()

    logger.info("password changed for user %s; all prior sessions revoked", user.id)
    return {"status": "ok"}


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(RateLimiter("rate_limit_register_ip")), Depends(AccountRateLimiter("rate_limit_register_account"))])
async def register(request: Request, req: RegisterRequest, response: Response, db: AsyncSession = Depends(get_db_dependency)):
    """Create a new account with the 7-day, 50-run evaluation trial.

    The trial is the one TrialService defines (7 days, 50 solver runs, private
    trial organization and seeded workspace). There is no second trial definition
    here: duration and quota come from TrialService's defaults.

    Provisioning (organization, user, trial record, seeded workspace) is a single
    transaction that commits once at the end. A failure part-way rolls all of it
    back, so a failed signup leaves nothing behind and the same email can retry.
    """
    from sqlalchemy.exc import IntegrityError
    from suspensionlab.backend.services.trial_service import TrialService

    generic_conflict = "Registration could not be completed. If you already have an account, sign in or use password reset."
    # Pass B: anti-enumeration. The same generic conflict message is returned
    # whether the account exists or the insert races.
    existing = await db.execute(select(User).where(User.email == req.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=generic_conflict)

    try:
        trial_data = await TrialService.create_trial_organization(
            db=db,
            email=req.email,
            password=req.password,
            name=req.name or req.email.split("@")[0],
        )
    except HTTPException as exc:
        await db.rollback()
        if exc.status_code == 409:
            raise HTTPException(status_code=409, detail=generic_conflict)
        raise
    except IntegrityError:
        await db.rollback()
        raced = await db.execute(select(User).where(User.email == req.email.lower()))
        if raced.scalar_one_or_none():
            raise HTTPException(status_code=409, detail=generic_conflict)
        # Nothing was committed and the email is free: a transient collision, safe to retry.
        raise HTTPException(status_code=503, detail="Account setup hit a temporary conflict. Nothing was created; please try again.")
    except Exception:
        await db.rollback()
        raise

    user = trial_data["user"]
    trial = trial_data["trial"]

    token = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan, "is_trial": True})
    r_token = create_refresh_token({"sub": str(user.id), "email": user.email, "plan": user.plan, "is_trial": True})
    
    # Extract values before post-commit expiration
    t_status = trial.status
    t_expires = trial.expires_at.isoformat() if trial.expires_at else None
    u_id_str = str(user.id)
    u_email = user.email
    u_name = user.name or ""
    u_plan = user.plan
    u_onboarding = user.onboarding_complete
    
    # Create DB Session
    r_payload = decode_refresh_token(r_token)
    if r_payload:
        from user_agents import parse
        ua = request.headers.get("User-Agent", "Unknown")
        parsed_ua = parse(ua)
        user_agent_str = f"{parsed_ua.browser.family} on {parsed_ua.os.family}"
        device_type = "Mobile" if parsed_ua.is_mobile else ("Tablet" if parsed_ua.is_tablet else "Desktop")
        
        session_obj = UserSession(
            user_id=user.id,
            jti=r_payload["jti"],
            user_agent=user_agent_str,
            ip_address=request.client.host if request.client else None,
            device_type=device_type,
            expires_at=datetime.fromtimestamp(r_payload["exp"], tz=timezone.utc).replace(tzinfo=None)
        )
        db.add(session_obj)
        await db.commit()
    
    is_secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" or (settings.environment == "PROD")
    response.set_cookie(key="sl_token", value=token, httponly=True, samesite="lax", secure=is_secure, path="/")
    response.set_cookie(key="sl_refresh_token", value=r_token, httponly=True, samesite="lax", secure=is_secure, path="/")
    response.set_cookie(key="sl_authed", value="true", httponly=False, samesite="lax", secure=is_secure, path="/") # Helper for middleware
    
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, samesite="lax", secure=is_secure, path="/")
    
    return AuthResponse(
        token=token,
        refresh_token=r_token,
        user_id=u_id_str,
        email=u_email,
        name=u_name,
        plan=u_plan,
        onboarding_complete=u_onboarding,
        is_trial=True,
        trial_status=t_status,
        trial_expires_at=t_expires,
        redirect_url="/evaluation",
    )


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(RateLimiter("rate_limit_auth_ip")), Depends(AccountRateLimiter("rate_limit_login_account"))])
async def login(request: Request, req: LoginRequest, response: Response, db: AsyncSession = Depends(get_db_dependency)):
    """Authenticate with email + password, returns JWT."""
    from suspensionlab.backend.security.rate_limit import check_progressive_penalty, record_login_failure
    try:
        await check_progressive_penalty(request, req.email)
    except Exception as e:
        if isinstance(e, HTTPException) or e.__class__.__name__ == "RateLimitExceededError":
            raise HTTPException(status_code=429, detail=str(e))

    result = await db.execute(
        select(User).where(User.email == req.email.lower(), User.deleted_at.is_(None))
    )
    user: User | None = result.scalar_one_or_none()

    loop = asyncio.get_running_loop()
    if not user:
        await record_login_failure(request, req.email)
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    is_valid, needs_rehash = await loop.run_in_executor(None, verify_password, req.password, user.password_hash)
    if not is_valid:
        await record_login_failure(request, req.email)
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    if needs_rehash:
        user.password_hash = await loop.run_in_executor(None, hash_password, req.password)
        await db.commit()

    # Downgrade from trial if expired
    if user.plan == PlanTier.PRO and user.trial_ends_at:
        trial_end = user.trial_ends_at
        # Ensure comparison is timezone-aware
        now_utc = datetime.now(timezone.utc)
        if trial_end.tzinfo is None:
            from datetime import timezone as _tz
            trial_end = trial_end.replace(tzinfo=_tz.utc)
        if now_utc > trial_end:
            user.plan = PlanTier.FREE
            await db.commit()
            await db.refresh(user)

    token = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    r_token = create_refresh_token({"sub": str(user.id), "email": user.email})
    
    # Extract values before post-commit expiration
    u_id_str = str(user.id)
    u_email = user.email
    u_name = user.name or ""
    u_plan = user.plan
    u_onboarding = user.onboarding_complete
    
    # Create DB Session
    r_payload = decode_refresh_token(r_token)
    if r_payload:
        from user_agents import parse
        ua = request.headers.get("User-Agent", "Unknown")
        parsed_ua = parse(ua)
        user_agent_str = f"{parsed_ua.browser.family} on {parsed_ua.os.family}"
        device_type = "Mobile" if parsed_ua.is_mobile else ("Tablet" if parsed_ua.is_tablet else "Desktop")
        
        session_obj = UserSession(
            user_id=user.id,
            jti=r_payload["jti"],
            user_agent=user_agent_str,
            ip_address=request.client.host if request.client else None,
            device_type=device_type,
            expires_at=datetime.fromtimestamp(r_payload["exp"], tz=timezone.utc).replace(tzinfo=None)
        )
        db.add(session_obj)
        await db.commit()
    
    is_secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" or (settings.environment == "PROD")
    response.set_cookie(key="sl_token", value=token, httponly=True, samesite="lax", secure=is_secure, path="/")
    response.set_cookie(key="sl_refresh_token", value=r_token, httponly=True, samesite="lax", secure=is_secure, path="/")
    response.set_cookie(key="sl_authed", value="true", httponly=False, samesite="lax", secure=is_secure, path="/") # Helper for middleware
    
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, samesite="lax", secure=is_secure, path="/")

    from suspensionlab.backend.database.models.trial import Trial
    from sqlalchemy import or_
    trial_res = await db.execute(
        select(Trial).where(
            or_(Trial.user_id == user.id, Trial.organization_id == user.organization_id),
            Trial.deleted_at.is_(None)
        )
    )
    user_trial = trial_res.scalar_one_or_none()
    active_trial = user_trial if (user_trial and user_trial.status != "CONVERTED") else None
    is_trial_user = bool(active_trial) or (user.plan == PlanTier.TRIAL.value)
    target_redirect = "/evaluation" if is_trial_user else "/quarter-car"

    t_status = None
    t_expires = None
    if active_trial:
        if active_trial.is_expired():
            active_trial.status = "EXPIRED"
        t_status = active_trial.status
        t_expires = active_trial.expires_at.isoformat() if active_trial.expires_at else None

    return AuthResponse(
        token=token,
        refresh_token=r_token,
        user_id=u_id_str,
        email=u_email,
        name=u_name,
        plan=u_plan,
        onboarding_complete=u_onboarding,
        is_trial=is_trial_user,
        trial_status=t_status,
        trial_expires_at=t_expires,
        redirect_url=target_redirect,
    )


@router.get("/me", response_model=UserMeResponse, dependencies=[Depends(RateLimiter("rate_limit_session"))])
async def get_me(request: Request, db: AsyncSession = Depends(get_db_dependency)):
    """Get current user info from Bearer token or HttpOnly cookie."""
    from suspensionlab.backend.security.jwt_utils import decode_access_token_with_reason
    from suspensionlab.backend.core.errors import AuthenticationError
    auth_header = request.headers.get("Authorization", "")
    token = None
    
    if auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
    else:
        token = request.cookies.get("sl_token")
        
    if not token:
        # A visitor with no cookie at all: signed out, not "session expired".
        raise AuthenticationError(
            "Missing or invalid Authorization header or cookie.", code="auth_required"
        )
    payload, refusal = decode_access_token_with_reason(token)
    if not payload:
        # Distinct stable codes: the page needs to know a session simply ran out
        # (offer sign-in) from a cookie that was never valid (clear it and stay).
        if refusal == "expired":
            raise AuthenticationError("Token has expired. Sign in again.", code="token_expired")
        raise AuthenticationError("Token is invalid or expired.", code="token_invalid")
    from suspensionlab.backend.security.jwt_utils import (
        RevocationStateUnavailable,
        revocation_state,
        token_issued_at,
    )

    try:
        _jti_revoked, _cutoff_at = await revocation_state(
            payload.get("jti"), payload.get("sub"), db=db
        )
    except RevocationStateUnavailable as exc:
        logger.critical("Revocation state unavailable; refusing session read. %s", exc)
        raise AuthenticationError(
            "Your session could not be verified because the revocation store is "
            "unavailable. Sign in again.",
            code="revocation_state_unavailable",
        ) from exc
    _issued_at = token_issued_at(payload)
    if _jti_revoked or (
        _cutoff_at is not None and _issued_at is not None and _issued_at <= int(_cutoff_at)
    ):
        raise AuthenticationError("Token has been revoked.", code="token_revoked")

    import uuid as _uuid
    try:
        user_uuid = _uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid token subject.")
    # Team Pass: a team member's entitlement lives on the team, and an expired
    # paid period lives on plan_ends_at. /auth/me used to report the raw user
    # plan, so a paying team member was shown FREE (and gated out of ENTERPRISE
    # pages by the UI) while the API let them in, and a buyer whose paid period
    # had ended still looked subscribed. Report the same effective plan the API
    # authorises on, which is what /users/me already did.
    from sqlalchemy.orm import joinedload
    result = await db.execute(
        select(User).options(joinedload(User.team), joinedload(User.organization)).where(User.id == user_uuid)
    )
    user: User | None = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    perms = set()
    if user.team_id and user.team_role:
        perms.update(get_role_permissions(user.team_role))
    if user.organization_id and user.org_role:
        perms.update(get_role_permissions(user.org_role))
    if user.is_admin:
        perms.update([p.value for p in Permission])
    if not user.team_id and not user.organization_id:
        perms.update(get_role_permissions("solo"))

    from suspensionlab.backend.database.models.trial import Trial
    from sqlalchemy import or_
    trial_res = await db.execute(
        select(Trial).where(
            or_(Trial.user_id == user.id, Trial.organization_id == user.organization_id),
            Trial.deleted_at.is_(None)
        )
    )
    user_trial = trial_res.scalar_one_or_none()
    active_trial = user_trial if (user_trial and user_trial.status != "CONVERTED") else None
    is_trial_user = bool(active_trial) or (user.plan == PlanTier.TRIAL.value)
    target_redirect = "/evaluation" if is_trial_user else "/quarter-car"
    t_status = None
    t_expires = None
    if active_trial:
        if active_trial.is_expired():
            active_trial.status = "EXPIRED"
        t_status = active_trial.status
        t_expires = active_trial.expires_at.isoformat() if active_trial.expires_at else None

    return UserMeResponse(
        user_id=str(user.id),
        email=user.email,
        name=user.name or "",
        plan=_effective_user_plan(user),
        onboarding_complete=user.onboarding_complete,
        created_at=user.created_at.isoformat() if user.created_at else "",
        team_id=str(user.team_id) if user.team_id else None,
        team_role=user.team_role,
        org_role=user.org_role,
        organization_id=str(user.organization_id) if user.organization_id else None,
        is_admin=False if is_trial_user else bool(user.is_admin),
        is_trial=is_trial_user,
        trial_status=t_status,
        trial_expires_at=t_expires,
        redirect_url=target_redirect,
        permissions=sorted(list(perms)),
    )


@router.get("/status", dependencies=[Depends(RateLimiter("rate_limit_session"))])
async def get_auth_status(request: Request):
    """Lightweight session/health validation endpoint."""
    from suspensionlab.backend.security.jwt_utils import decode_access_token
    auth_header = request.headers.get("Authorization", "")
    token = None
    if auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
    else:
        token = request.cookies.get("sl_token")

    if not token:
        return {"authenticated": False, "status": "unauthenticated"}
    payload = decode_access_token(token)
    if not payload:
        return {"authenticated": False, "status": "expired"}
    if await _is_revoked(payload.get("jti")):
        return {"authenticated": False, "status": "revoked"}
    return {
        "authenticated": True,
        "user_id": payload.get("sub"),
        "status": "active",
        "plan": payload.get("plan", "FREE"),
    }


@router.post("/onboard")
async def complete_onboarding(request: Request, db: AsyncSession = Depends(get_db_dependency)):
    """Mark the user's onboarding as complete."""
    from suspensionlab.backend.security.jwt_utils import decode_access_token
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.removeprefix("Bearer ").strip()
    if not token:
        token = request.cookies.get("sl_token", "").strip()

    payload = decode_access_token(token) if token else None
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token.")

    # FIXED: Check token revocation — a logged-out token must not complete onboarding.
    if await _is_revoked(payload.get("jti", "")):
        raise HTTPException(status_code=401, detail="Token has been revoked.")

    import uuid as _uuid
    try:
        user_uuid = _uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid token subject.")
    result = await db.execute(select(User).where(User.id == user_uuid, User.deleted_at == None))
    user: User | None = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.onboarding_complete = True
    await db.commit()
    return {"status": "ok"}
