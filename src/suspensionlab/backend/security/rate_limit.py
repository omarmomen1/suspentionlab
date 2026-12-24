import time
import threading
from collections import defaultdict, deque
from fastapi import Request, HTTPException, status, Response
from suspensionlab.backend.config import settings
from suspensionlab.backend.core.errors import RateLimitExceededError
import logging

logger = logging.getLogger(__name__)

_WINDOW_UNITS = {"second": 1, "minute": 60, "hour": 3600}


def parse_rate_limit(limit_str: str) -> tuple[int, int]:
    """Parse "<count>/<window>" where window is a unit, or a multiplier plus a unit.

    "10/minute" is ten a minute. "10/15minute" is ten per fifteen minutes, which the
    account limits need: a fifteen-minute window cannot be expressed in any single unit
    the original parser understood, and rounding it to an hour or a minute changes the
    number the auditor ruled on.
    """
    try:
        count_str, window_str = limit_str.split("/")
        count = int(count_str)
        window_str = window_str.strip().lower()
        if window_str in _WINDOW_UNITS:
            return count, _WINDOW_UNITS[window_str]
        for unit, seconds in _WINDOW_UNITS.items():
            for suffix in (unit, unit + "s"):
                if window_str.endswith(suffix):
                    multiplier = window_str[: -len(suffix)].strip()
                    if not multiplier:
                        return count, seconds
                    return count, int(float(multiplier) * seconds)
        return count, 60
    except Exception:
        return 5, 60


# ── In-memory fallback rate limiter (thread-safe sliding window) ──────────────
# Used when Redis is unavailable. Keeps per-key deques of request timestamps.
_fallback_lock = threading.Lock()
_fallback_store: dict[str, deque] = defaultdict(deque)

def _in_memory_check(redis_key: str, limit_count: int, window_seconds: int) -> int:
    """
    Thread-safe sliding window check using an in-memory deque.
    Returns the current request count after adding this request.
    Raises RateLimitExceededError if limit exceeded.
    """
    now = time.time()
    cutoff = now - window_seconds
    with _fallback_lock:
        dq = _fallback_store[redis_key]
        # Prevent memory leak from abandoned keys
        if len(_fallback_store) > 100000:
            keys_to_delete = [k for k, v in _fallback_store.items() if not v or v[-1] < cutoff]
            for k in keys_to_delete:
                del _fallback_store[k]
        
        # Remove expired timestamps
        while dq and dq[0] < cutoff:
            dq.popleft()
        count = len(dq)
        if count >= limit_count:
            raise RateLimitExceededError("Rate limit exceeded. Please try again later.")
        dq.append(now)
        return count + 1


class RateLimiter:
    def __init__(self, limit_config_key: str):
        self.limit_config_key = limit_config_key

    async def __call__(self, request: Request, response: Response):
        limit_str = getattr(settings, self.limit_config_key, "5/minute")
        limit_count, window_seconds = parse_rate_limit(limit_str)

        # Determine user_id to correctly scope the rate limit
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            from suspensionlab.backend.security.jwt_utils import decode_access_token
            token = request.cookies.get("sl_token")
            if not token:
                auth_header = request.headers.get("Authorization", "")
                if auth_header.startswith("Bearer "):
                    token = auth_header.removeprefix("Bearer ").strip()
            if token:
                payload = decode_access_token(token)
                if payload and payload.get("sub"):
                    user_id = payload.get("sub")

        if user_id:
            redis_key = f"rate_limit:{self.limit_config_key}:user:{user_id}"
            audit_id = user_id
        else:
            # For unauthenticated requests (e.g. login, register, forgot-password, public endpoints),
            # rate limit by client IP. On this deployment the peer is the studio, so this is a
            # flood brake rather than a per-client identity: the per-account limits below are what
            # tell one person's attempts apart from another's.
            client_ip = request.client.host if request.client else "unknown"
            redis_key = f"rate_limit:{self.limit_config_key}:ip:{client_ip}"
            audit_id = None

        return await _enforce(
            request, response, self.limit_config_key, limit_count, window_seconds, redis_key, audit_id
        )


async def _enforce(
    request: Request,
    response: Response,
    limit_key: str,
    limit_count: int,
    window_seconds: int,
    redis_key: str,
    audit_id,
):
    """Count this request against `redis_key` and refuse if the window is full."""
    from suspensionlab.backend.core import redis_client
    async_redis_conn = redis_client.get_async_redis_conn()
    now = time.time()

    # ── Redis path (preferred) ────────────────────────────────────────────
    if async_redis_conn is not None:
        try:
            import uuid
            pipeline = async_redis_conn.pipeline(transaction=True)
            pipeline.zremrangebyscore(redis_key, 0, now - window_seconds)
            pipeline.zadd(redis_key, {f"{now}:{uuid.uuid4()}": now})
            pipeline.zcard(redis_key)
            pipeline.expire(redis_key, window_seconds)
            results = await pipeline.execute()
            current_count = results[2]

            remaining = max(0, limit_count - current_count)
            response.headers["X-RateLimit-Limit"] = str(limit_count)
            response.headers["X-RateLimit-Remaining"] = str(remaining)

            if current_count > limit_count:
                response.headers["Retry-After"] = str(window_seconds)
                from suspensionlab.backend.security.audit import log_audit_event
                log_audit_event(
                    "RATE_LIMIT_VIOLATION",
                    user_id=audit_id,
                    ip=request.client.host if request.client else "unknown",
                    metadata={"route": request.url.path, "limit_key": limit_key}
                )
                raise RateLimitExceededError("Rate limit exceeded. Please try again later.")
            return True

        except RateLimitExceededError:
            raise
        except Exception as redis_err:
            # Redis command failed — fall through to in-memory fallback
            logger.warning(
                "Redis rate limit command failed (%s), switching to in-memory fallback for %s",
                redis_err, redis_key
            )

    # ── In-memory fallback (fail-CLOSED — never fully open) ───────────────
    # Billing endpoints get a tighter fallback to prevent financial abuse
    path = request.url.path
    is_billing = path.startswith("/billing")
    fallback_limit = min(limit_count, 50) if is_billing else limit_count

    try:
        current_count = _in_memory_check(redis_key, fallback_limit, window_seconds)
        remaining = max(0, fallback_limit - current_count)
        response.headers["X-RateLimit-Limit"] = str(fallback_limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Fallback"] = "in-memory"
        return True
    except RateLimitExceededError:
        logger.warning(
            "In-memory rate limit exceeded for %s on %s",
            redis_key, path
        )
        response.headers["Retry-After"] = str(window_seconds)
        raise

def _normalise_account(value) -> str | None:
    """The account a request names, in the form every path will agree on."""
    if not isinstance(value, str):
        return None
    normalised = value.strip().lower()
    return normalised or None


async def _account_from_request(request: Request, field: str) -> str | None:
    """Read the account identifier out of the request body.

    `await request.body()` caches on the Request, so the route still parses the same body
    afterwards. A body that is absent or not JSON yields None rather than a shared bucket:
    an unkeyable request is the address brake's business, and a shared bucket would refuse
    everybody the way the old address window did.
    """
    try:
        body = await request.body()
    except Exception:
        return None
    if not body:
        return None
    try:
        import json
        payload = json.loads(body)
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    value = _normalise_account(payload.get(field))
    if value is None:
        return None
    if field == "token":
        # A reset token identifies the account it was issued for, but it is also a secret:
        # key on a digest so it never lands in a Redis key or a log line.
        import hashlib
        return "token:" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
    return value


class AccountRateLimiter:
    """Limit a request against the account it names rather than the address it came from.

    Sixteen different people signing up from one address is a normal morning; sixteen
    attempts on one account is an attack. A single address window cannot tell those apart
    at any number, so the auth limits are keyed here and the address limiter stays as a
    flood brake beside them. Both run, and either can refuse.
    """

    def __init__(self, limit_config_key: str, field: str = "email"):
        self.limit_config_key = limit_config_key
        self.field = field

    async def __call__(self, request: Request, response: Response):
        limit_str = getattr(settings, self.limit_config_key, "5/15minute")
        limit_count, window_seconds = parse_rate_limit(limit_str)
        account = await _account_from_request(request, self.field)
        if not account:
            return True
        redis_key = f"rate_limit:{self.limit_config_key}:acct:{account}"
        return await _enforce(
            request, response, self.limit_config_key, limit_count, window_seconds, redis_key, None
        )


def _session_digest(value) -> str | None:
    """The session a request carries, digested so the secret never becomes a key.

    A refresh token is a bearer secret. Writing it into a Redis key, or into the audit line a
    violation produces, would put a live credential somewhere it must never be, so the key is
    the digest and the token itself goes nowhere.
    """
    if not isinstance(value, str):
        return None
    token = value.strip()
    if not token:
        return None
    import hashlib
    return "sess:" + hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]


async def _session_from_request(request: Request, cookie: str, field: str) -> str | None:
    """The session digest for a request: the cookie first, then the body older bundles send.

    `await request.body()` caches on the Request, so the route still parses the same body
    afterwards. A request carrying neither is the address brake's business, never a shared
    bucket's: refusing every visitor because one caller had no cookie is the defect this
    replaces.
    """
    digest = _session_digest(request.cookies.get(cookie))
    if digest:
        return digest
    try:
        body = await request.body()
    except Exception:
        return None
    if not body:
        return None
    try:
        import json
        payload = json.loads(body)
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    return _session_digest(payload.get(field))


class SessionRateLimiter:
    """Limit a request against the session it carries rather than the address it came from.

    /refresh is the route every returning visitor takes, and the browser sends it with the
    HttpOnly refresh cookie after a 401. Keyed on the address it is one window shared by every
    visitor behind the studio's proxy, and refreshes arrive in clusters because access tokens
    issued together expire together - so the sixty-first person in a burst loses their session
    to somebody else's traffic. Keyed on the session, a visitor's refresh rate is their own.

    The address limiter stays mounted beside this one as the flood brake. Both run, and either
    can refuse.
    """

    def __init__(
        self,
        limit_config_key: str,
        cookie: str = "sl_refresh_token",
        field: str = "refresh_token",
    ):
        self.limit_config_key = limit_config_key
        self.cookie = cookie
        self.field = field

    async def __call__(self, request: Request, response: Response):
        limit_str = getattr(settings, self.limit_config_key, "10/15minute")
        limit_count, window_seconds = parse_rate_limit(limit_str)
        session = await _session_from_request(request, self.cookie, self.field)
        if not session:
            return True
        redis_key = f"rate_limit:{self.limit_config_key}:{session}"
        return await _enforce(
            request, response, self.limit_config_key, limit_count, window_seconds, redis_key, None
        )


async def record_login_failure(request: Request, email: str):
    from suspensionlab.backend.core import redis_client
    async_redis_conn = redis_client.get_async_redis_conn()
    if not async_redis_conn:
        return
    now = time.time()
    ip = request.client.host if request.client else "unknown"
    redis_key = f"login_failures:{email.lower()}:{ip}"
    # Pass B: per-account (email-only) counter so rotating IPs cannot bypass
    # the brute-force lockout. 15-minute window, 20-failure ceiling.
    email_key = f"login_failures_email:{email.lower()}"
    try:
        import uuid
        pipeline = async_redis_conn.pipeline(transaction=True)
        # Keep failures for 1 hour window
        pipeline.zremrangebyscore(redis_key, 0, now - 3600)
        pipeline.zadd(redis_key, {f"{now}:{uuid.uuid4()}": now})
        pipeline.expire(redis_key, 3600)
        pipeline.zremrangebyscore(email_key, 0, now - 900)
        pipeline.zadd(email_key, {f"{now}:{uuid.uuid4()}": now})
        pipeline.expire(email_key, 900)
        await pipeline.execute()
    except Exception:
        pass

async def check_progressive_penalty(request: Request, email: str):
    from suspensionlab.backend.core import redis_client
    async_redis_conn = redis_client.get_async_redis_conn()
    if not async_redis_conn:
        return
    now = time.time()
    ip = request.client.host if request.client else "unknown"
    redis_key = f"login_failures:{email.lower()}:{ip}"
    try:
        # Pass B: per-account ceiling checked first — independent of source IP.
        email_key = f"login_failures_email:{email.lower()}"
        try:
            await async_redis_conn.zremrangebyscore(email_key, 0, now - 900)
            email_count = await async_redis_conn.zcard(email_key)
        except Exception:
            email_count = 0
        if email_count >= 20:
            raise RateLimitExceededError("Too many failed attempts on this account. Try again in 15 minutes.")
        count = await async_redis_conn.zcard(redis_key)
        if count >= 20:
            raise RateLimitExceededError("Too many failed attempts. Try again in 1 hour.")
        elif count >= 10:
            last = await async_redis_conn.zrange(redis_key, -1, -1, withscores=True)
            if last and now - last[0][1] < 300:
                raise RateLimitExceededError("Too many failed attempts. Try again in 5 minutes.")
        elif count >= 5:
            last = await async_redis_conn.zrange(redis_key, -1, -1, withscores=True)
            if last and now - last[0][1] < 30:
                raise RateLimitExceededError("Too many failed attempts. Try again in 30 seconds.")
    except RateLimitExceededError:
        raise
    except Exception:
        pass
