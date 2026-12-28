"""
backend/security/jwt_utils.py
JWT token creation and verification for SuspensionLab auth.
"""
from __future__ import annotations

import os
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Tuple

import jwt
from jwt.exceptions import PyJWTError
import bcrypt
from passlib.context import CryptContext

# ─── Config ──────────────────────────────────────────────────────────────────

JWT_ACTIVE_KEY = os.getenv("JWT_ACTIVE_KEY", "v1")

def get_jwt_keys() -> dict[str, str]:
    jwt_keys_env = os.getenv("JWT_KEYS")
    keys = {}
    
    if jwt_keys_env:
        try:
            keys = json.loads(jwt_keys_env)
        except Exception:
            raise RuntimeError("CRITICAL: JWT_KEYS environment variable is not valid JSON!")
    
    if JWT_ACTIVE_KEY not in keys:
        legacy_key = os.getenv("JWT_SECRET_KEY")
        if legacy_key:
            keys[JWT_ACTIVE_KEY] = legacy_key
            
    if not keys:
        raise RuntimeError("CRITICAL: JWT_KEYS or JWT_SECRET_KEY environment variable is missing! Refusing to start with hardcoded secrets.")
        
    if JWT_ACTIVE_KEY not in keys:
        raise RuntimeError(f"CRITICAL: JWT_ACTIVE_KEY ({JWT_ACTIVE_KEY}) not found in available keys!")
        
    return keys


ALGORITHM  = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # Default 24 hours (1440 min)
REFRESH_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

# Argon2 is preferred, bcrypt supported for legacy hashes via raw bcrypt
pwd_context = CryptContext(schemes=["argon2"])

def hash_password(plain: str) -> str:
    """Hash a password using Argon2id."""
    return pwd_context.hash(plain)

def verify_password(plain: str, hashed: str) -> Tuple[bool, bool]:
    """
    Verify password and check if it needs to be re-hashed (e.g. from bcrypt to argon2).
    Returns (is_valid, needs_rehash).
    """
    if hashed.startswith("$2b$") or hashed.startswith("$2a$") or hashed.startswith("$2y$"):
        # Legacy bcrypt hash
        try:
            import bcrypt
            is_valid = bcrypt.checkpw(plain.encode('utf-8'), hashed.encode('utf-8'))
            return is_valid, is_valid  # if valid, it needs rehash to Argon2
        except ValueError:
            return False, False

    try:
        is_valid = pwd_context.verify(plain, hashed)
        needs_rehash = pwd_context.needs_update(hashed)
        return is_valid, needs_rehash
    except ValueError:
        return False, False

# ─── JWT helpers ──────────────────────────────────────────────────────────────

def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    # Inject jti (JWT ID) for revocation tracking
    jti = str(uuid.uuid4())
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc), "type": "access", "jti": jti})
    
    # Use kid header for key rotation
    headers = {"kid": JWT_ACTIVE_KEY}
    keys = get_jwt_keys()
    return jwt.encode(to_encode, keys[JWT_ACTIVE_KEY], algorithm=ALGORITHM, headers=headers)

def create_refresh_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=REFRESH_TOKEN_EXPIRE_MINUTES))
    jti = str(uuid.uuid4())
    # iat is what a session cut-off is compared against. Without it a refresh token can only be
    # judged by its exp, which is seven days out, so a pre-change refresh token would read as
    # issued in the future and survive the change.
    to_encode.update(
        {"exp": expire, "iat": datetime.now(timezone.utc), "type": "refresh", "jti": jti}
    )
    
    headers = {"kid": JWT_ACTIVE_KEY}
    keys = get_jwt_keys()
    return jwt.encode(to_encode, keys[JWT_ACTIVE_KEY], algorithm=ALGORITHM, headers=headers)

def _decode_token_with_rotation(token: str) -> dict[str, Any] | None:
    """Decodes token dynamically handling the `kid` header for rotation."""
    try:
        unverified_headers = jwt.get_unverified_header(token)
        kid = unverified_headers.get("kid", "v1")
        
        keys = get_jwt_keys()
        # SECURITY: Reject tokens with unknown kid outright — do NOT fall back to
        # the active key, as that would allow a forged token with an arbitrary kid
        # header to potentially match the active key's signature.
        if not isinstance(kid, str) or kid not in keys:
            return None
        secret_key = keys[kid]
        
        return jwt.decode(token, secret_key, algorithms=[ALGORITHM])
    except PyJWTError:
        return None

def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decodes and validates an access token. Returns None if invalid or wrong type."""
    payload = _decode_token_with_rotation(token)
    if not payload or payload.get("type") != "access":
        return None
    return payload


def decode_access_token_with_reason(token: str) -> Tuple[dict[str, Any] | None, str | None]:
    """
    Like decode_access_token, but says why a token was refused:

      (payload, None)     the token is a valid access token
      (None, "expired")   the signature and key were good, but `exp` has passed
      (None, "invalid")   anything else: bad signature, unknown kid, wrong type, malformed

    A caller needs the difference to tell an engineer whose session simply ran out
    (sign in again) from one presenting a token that was never valid. Both are 401s,
    but only the first is a normal end of session, and neither is a solver failure.
    """
    try:
        unverified_headers = jwt.get_unverified_header(token)
    except PyJWTError:
        return None, "invalid"
    kid = unverified_headers.get("kid", "v1")
    keys = get_jwt_keys()
    # Same fail-closed rule as _decode_token_with_rotation: an unknown kid is never
    # checked against the active key.
    if not isinstance(kid, str) or kid not in keys:
        return None, "invalid"
    try:
        payload = jwt.decode(token, keys[kid], algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        return None, "expired"
    except PyJWTError:
        return None, "invalid"
    if payload.get("type") != "access":
        return None, "invalid"
    return payload, None

def decode_refresh_token(token: str) -> dict[str, Any] | None:
    """Decodes and validates a refresh token."""
    payload = _decode_token_with_rotation(token)
    if not payload or payload.get("type") != "refresh":
        return None
    return payload


def create_password_reset_token(user_id: str, expires_delta: timedelta | None = None) -> str:
    """Create a dedicated single-purpose password reset JWT (cannot be used as an access token)."""
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=1))
    jti = str(uuid.uuid4())
    to_encode = {"sub": user_id, "exp": expire, "type": "password_reset", "jti": jti}
    headers = {"kid": JWT_ACTIVE_KEY}
    keys = get_jwt_keys()
    return jwt.encode(to_encode, keys[JWT_ACTIVE_KEY], algorithm=ALGORITHM, headers=headers)


def decode_password_reset_token(token: str) -> dict[str, Any] | None:
    """Decode and validate a password_reset token strictly."""
    payload = _decode_token_with_rotation(token)
    if not payload or payload.get("type") != "password_reset":
        return None
    return payload


# ─────────────────────────────────────────────────────────────────────────────
# Session Revocation & JWKS Key Management (Finding 50)
# ─────────────────────────────────────────────────────────────────────────────

class TokenRevocationRegistry:
    """In-memory and Redis-compatible revocation & reuse detection registry."""
    _revoked_jtis: set[str] = set()
    _used_refresh_jtis: set[str] = set()

    @classmethod
    def revoke_jti(cls, jti: str) -> None:
        cls._revoked_jtis.add(jti)

    @classmethod
    def is_revoked(cls, jti: str) -> bool:
        return jti in cls._revoked_jtis

    @classmethod
    def register_refresh_use(cls, jti: str) -> bool:
        """
        Record refresh token use. Returns True if this is the first use.
        Returns False if REUSE is detected (triggers family revocation).
        """
        if jti in cls._used_refresh_jtis:
            # Token reuse detected! Invalidate all related sessions.
            return False
        cls._used_refresh_jtis.add(jti)
        return True


USER_CUTOFF_JTI_PREFIX = "user-cutoff:"


def user_cutoff_jti(user_id: str) -> str:
    """The durable marker that says every token this user held before it is dead."""
    return f"{USER_CUTOFF_JTI_PREFIX}{user_id}"


def token_issued_at(payload: dict | None) -> float | None:
    """When the token was minted, as an epoch second.

    New tokens carry `iat`. Older ones do not, and for those the issue time is the expiry minus
    the access-token lifetime, which is exact because every caller uses the default lifetime.
    """
    if not payload:
        return None
    iat = payload.get("iat")
    if iat is not None:
        try:
            return float(iat)
        except (TypeError, ValueError):
            return None
    exp = payload.get("exp")
    if exp is None:
        return None
    try:
        return float(exp) - ACCESS_TOKEN_EXPIRE_MINUTES * 60
    except (TypeError, ValueError):
        return None


async def record_user_token_cutoff(user_id: str, reason: str = "password_change", db=None) -> None:
    """Mark every access token this user already holds as dead, durably.

    An access token is not stored anywhere, so there is no list of them to revoke. The cut-off is
    one marker row: any token issued at or before its timestamp is refused. It self-expires with
    the longest life an access token can have, so the table does not grow without bound.
    """
    if not user_id:
        return
    from datetime import datetime, timezone

    from sqlalchemy import select

    from suspensionlab.backend.database.core import SessionLocal
    from suspensionlab.backend.database.models.revoked_token import RevokedToken

    marker = user_cutoff_jti(user_id)
    # The marker has to outlive every credential it must refuse, and the longest-lived one is the
    # refresh token, not the access token. Sized to the access token it expired after 24 hours
    # while refresh tokens live for 7 days, so a pre-change refresh token could mint a brand-new
    # access token in that window and the cut-off would have nothing left to compare against.
    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=max(ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_MINUTES))
    ).replace(tzinfo=None)

    async def _write(session) -> None:
        row = await session.get(RevokedToken, marker)
        if row is None:
            # Stamp the boundary in Python rather than leaning on the column's server default:
            # the default truncates to the second, and a second of resolution would refuse the
            # session a user opens immediately after changing their password.
            session.add(
                RevokedToken(
                    jti=marker,
                    reason=reason,
                    expires_at=expires_at,
                    revoked_at=datetime.now(timezone.utc),
                )
            )
        else:
            # A later cut-off must move forward, never back: the timestamp is the boundary.
            row.revoked_at = datetime.now(timezone.utc)
            row.expires_at = expires_at
            row.reason = reason
        await session.commit()

    if db is not None:
        await _write(db)
        return
    async with SessionLocal() as session:
        await _write(session)


class RevocationStateUnavailable(RuntimeError):
    """Revocation state could not be established, so the token cannot be trusted.

    Raised when the in-memory registry, Redis and the durable revoked_tokens table all
    fail to answer. Callers must refuse the token rather than read an unreadable store
    as "not revoked": that is the direction that lets a revoked session keep working.
    """


async def revocation_state(jti: str | None, user_id: str | None, db=None) -> tuple[bool, float | None]:
    """Is this jti revoked, and when was this user's last token cut-off.

    One query answers both, so the per-request cost does not change: the caller already ran the
    jti lookup, and this replaces it rather than adding to it.
    """
    if TokenRevocationRegistry.is_revoked(jti):
        return True, None
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        async_redis = get_async_redis_conn()
        if async_redis and jti:
            val = await async_redis.get(f"revoked:{jti}")
            if val is not None:
                return True, None
    except Exception:
        pass
    if not jti and not user_id:
        return False, None
    try:
        from sqlalchemy import select

        from suspensionlab.backend.database.core import SessionLocal
        from suspensionlab.backend.database.models.revoked_token import RevokedToken

        keys = [k for k in (jti, user_cutoff_jti(user_id) if user_id else None) if k]

        async def _read(session):
            return (
                await session.execute(
                    select(RevokedToken.jti, RevokedToken.revoked_at).where(
                        RevokedToken.jti.in_(keys)
                    )
                )
            ).all()

        if db is not None:
            rows = await _read(db)
        else:
            async with SessionLocal() as session:
                rows = await _read(session)
        revoked = False
        cutoff = None
        marker = user_cutoff_jti(user_id) if user_id else None
        for row_jti, revoked_at in rows:
            if row_jti == jti:
                revoked = True
            elif marker and row_jti == marker and revoked_at is not None:
                cutoff = revoked_at.timestamp() if revoked_at.tzinfo else revoked_at.replace(tzinfo=timezone.utc).timestamp()
        return revoked, cutoff
    except Exception as exc:
        # The durable store could not be read, so neither the jti nor the account cut-off
        # can be established. Returning (False, None) here accepted a revoked token
        # whenever the database was unreachable, which is fail-open on the one check that
        # decides whether a session may still be used.
        raise RevocationStateUnavailable(
            "Revocation state could not be established: the durable revoked_tokens store "
            "could not be read."
        ) from exc


async def is_jti_revoked(jti: str | None) -> bool:
    """
    Check if JTI is revoked. Lookup order: in-memory registry, Redis, then the
    durable revoked_tokens table so revocation does not fail open when Redis
    is unavailable (Pass B).
    """
    if not jti:
        return False
    if TokenRevocationRegistry.is_revoked(jti):
        return True
    try:
        from suspensionlab.backend.core.redis_client import get_async_redis_conn
        async_redis = get_async_redis_conn()
        if async_redis:
            val = await async_redis.get(f"revoked:{jti}")
            return val is not None
    except Exception:
        pass  # fall through to the durable DB fallback
    try:
        from sqlalchemy import select
        from suspensionlab.backend.database.core import SessionLocal
        from suspensionlab.backend.database.models.revoked_token import RevokedToken
        async with SessionLocal() as session:
            res = await session.execute(
                select(RevokedToken.jti).where(RevokedToken.jti == jti)
            )
            return res.scalar_one_or_none() is not None
    except Exception as exc:
        # Same rule as revocation_state: an unreadable store is not an answer. Returning
        # False here accepted a revoked token whenever the database was unreachable.
        raise RevocationStateUnavailable(
            "Revocation state could not be established: the durable revoked_tokens store "
            "could not be read."
        ) from exc


async def record_revoked_jti(jti: str, exp: float | int | None, reason: str) -> None:
    """
    Persist a revoked JTI to the durable revoked_tokens table (best effort).
    This is the fallback `is_jti_revoked` consults when Redis is down.
    """
    if not jti:
        return
    try:
        from sqlalchemy import select
        from suspensionlab.backend.database.core import SessionLocal
        from suspensionlab.backend.database.models.revoked_token import RevokedToken
        expires_at = None
        if exp:
            expires_at = datetime.fromtimestamp(float(exp), tz=timezone.utc).replace(tzinfo=None)
        async with SessionLocal() as session:
            existing = await session.execute(
                select(RevokedToken.jti).where(RevokedToken.jti == jti)
            )
            if existing.scalar_one_or_none() is None:
                session.add(RevokedToken(jti=jti, reason=reason, expires_at=expires_at))
                await session.commit()
    except Exception:
        pass  # durable persistence is best effort; Redis/memory already hold it


def get_public_jwks() -> dict[str, Any]:
    """Export public JWKS (JSON Web Key Set) metadata for internal verification."""
    keys = get_jwt_keys()
    jwks = []
    for kid in keys.keys():
        jwks.append({
            "kty": "oct",
            "kid": kid,
            "alg": ALGORITHM,
            "use": "sig",
            "status": "active" if kid == JWT_ACTIVE_KEY else "rotation_fallback",
        })
    return {"keys": jwks}


