import os
import json
import re
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from typing import List, Optional

# Secrets that must NEVER be used in production.
_KNOWN_DEFAULT_SECRET_PATTERNS = re.compile(
    r"(dev_jwt_secret|dev_secret|changeme|change_me|secret_key|placeholder|"
    r"example|dummy|test_secret|123456|abcdef|qwerty)",
    re.IGNORECASE,
)
_MIN_SECRET_LENGTH = 32


def _validate_secret_strength(name: str, value: str, environment: str = "DEV") -> None:
    """Reject weak/default/empty cryptographic secrets across all environments. Fail-fast, no fallbacks."""
    if not value or not value.strip():
        raise ValueError(
            f"CRITICAL: {name} is empty. "
            f"Refusing to start — configure a cryptographically strong secret."
        )
    if len(value) < _MIN_SECRET_LENGTH:
        raise ValueError(
            f"CRITICAL: {name} is shorter than {_MIN_SECRET_LENGTH} characters. "
            f"Refusing to start — use a generated secret (e.g. `openssl rand -hex 32`)."
        )
    if _KNOWN_DEFAULT_SECRET_PATTERNS.search(value):
        raise ValueError(
            f"CRITICAL: {name} matches a known default/weak secret pattern. "
            f"Refusing to start — generate a unique random secret."
        )


def validate_prod_secrets() -> None:
    """
    Startup gate validating required secrets.

    Validates every cryptographic secret used by the application and raises
    RuntimeError on any of the following conditions:
      * JWT_KEYS / JWT_SECRET_KEY missing entirely
      * Any JWT secret shorter than 32 characters
      * Any JWT secret matching a known default pattern (e.g. 'dev_jwt_secret_12345')
      * SCIM bearer token missing or weak when SCIM is enabled
      * OIDC client secret missing or weak when OIDC is enabled

    Called from the FastAPI lifespan handler — the process refuses to boot
    rather than silently falling back to an insecure default.
    """
    env = os.getenv("ENVIRONMENT", "DEV")

    # ── JWT signing secrets ────────────────────────────────────────────────
    jwt_keys_env = os.getenv("JWT_KEYS")
    jwt_legacy = os.getenv("JWT_SECRET_KEY")
    active_kid = os.getenv("JWT_ACTIVE_KEY", "v1")

    keys: dict = {}
    if jwt_keys_env:
        try:
            keys = json.loads(jwt_keys_env)
        except Exception as exc:
            raise RuntimeError(f"CRITICAL: JWT_KEYS is not valid JSON: {exc}")
    if not keys and jwt_legacy:
        keys[active_kid] = jwt_legacy
    if not keys:
        raise RuntimeError(
            f"CRITICAL: Neither JWT_KEYS nor JWT_SECRET_KEY is configured. "
            "Refusing to start with unsigned/forgeable tokens."
        )
    if active_kid not in keys:
        raise RuntimeError(
            f"CRITICAL: JWT_ACTIVE_KEY '{active_kid}' not present in JWT_KEYS."
        )
    for kid, secret in keys.items():
        _validate_secret_strength(f"JWT key '{kid}'", str(secret), env)

    # ── SCIM provisioning token ────────────────────────────────────────────
    scim_token = os.getenv("SCIM_BEARER_TOKEN")
    scim_enabled = os.getenv("SCIM_ENABLED", "false").lower() in ("1", "true", "yes")
    if scim_enabled:
        if not scim_token or not scim_token.strip():
            raise RuntimeError("CRITICAL: SCIM_ENABLED=true but SCIM_BEARER_TOKEN is not configured.")
        _validate_secret_strength("SCIM_BEARER_TOKEN", scim_token, env)

    # ── OIDC client secret ─────────────────────────────────────────────────
    oidc_enabled = os.getenv("OIDC_ENABLED", "false").lower() in ("1", "true", "yes")
    if oidc_enabled:
        for var in ("OIDC_ISSUER", "OIDC_CLIENT_ID"):
            if not os.getenv(var):
                raise RuntimeError(f"CRITICAL: OIDC_ENABLED=true but {var} is not set.")
        oidc_secret = os.getenv("OIDC_CLIENT_SECRET")
        if not oidc_secret or not oidc_secret.strip():
            raise RuntimeError("CRITICAL: OIDC_ENABLED=true but OIDC_CLIENT_SECRET is not configured.")
        _validate_secret_strength("OIDC_CLIENT_SECRET", oidc_secret, env)

    # License-key signing secret (Pass B: separated from JWT). A JWT secret
    # leak must never become license forgery, and JWT rotation must never
    # invalidate issued licenses. PROD requires a distinct secret.
    if env == "PROD":
        lic_secret = os.getenv("LICENSE_SIGNING_SECRET")
        if not lic_secret or not lic_secret.strip():
            raise RuntimeError(
                "CRITICAL: LICENSE_SIGNING_SECRET is not configured. "
                "License keys must be signed with a secret distinct from the JWT keys."
            )
        _validate_secret_strength("LICENSE_SIGNING_SECRET", lic_secret, env)
        if lic_secret in {str(v) for v in keys.values()}:
            raise RuntimeError(
                "CRITICAL: LICENSE_SIGNING_SECRET must be distinct from every JWT signing key."
            )

    # SAML RelayState HMAC secret (Pass B: separated from JWT).
    saml_enabled = os.getenv("ENABLE_SAML_SSO", "false").lower() in ("1", "true", "yes")
    if env == "PROD" and saml_enabled:
        saml_secret = os.getenv("SAML_RELAY_STATE_SECRET")
        if not saml_secret or not saml_secret.strip():
            raise RuntimeError(
                "CRITICAL: SAML is enabled but SAML_RELAY_STATE_SECRET is not configured. "
                "RelayState HMAC must use a secret distinct from the JWT keys."
            )
        _validate_secret_strength("SAML_RELAY_STATE_SECRET", saml_secret, env)
        if saml_secret in {str(v) for v in keys.values()}:
            raise RuntimeError(
                "CRITICAL: SAML_RELAY_STATE_SECRET must be distinct from every JWT signing key."
            )


class Settings(BaseSettings):
    environment: str = "DEV"

    # Transactional email. There is no provider key anywhere by default, and a missing key used to
    # be treated as "mock it and report success", which hid the fact that no reset, invite or
    # receipt could ever be delivered. Absent now means the send is refused and logged as an error.
    sendgrid_api_key: str | None = None
    sendgrid_from_email: str = "support@suspensionlab.pro"
    # MailerSend is the provider that actually has a key and a verified sender, so it is tried first.
    # The key comes from the environment (MAILERSEND_API_KEY) and is never written down here. The
    # From sits on MailerSend's trial domain because there is no custom domain yet; keeping it as a
    # default means a deployment has exactly one value to paste and cannot send from a mistyped
    # address. Swap it the day a domain exists.
    mailersend_api_key: str | None = None
    mailersend_from_email: str = "no-reply@test-pzkmgq7rnpml059v.mlsender.net"
    mailersend_from_name: str = "SuspensionLab"
    api_key: Optional[str] = None
    allow_origins: str = "http://localhost:8501,http://localhost:3000,http://localhost:3001"
    trusted_proxy_hosts: str = "127.0.0.1,::1"
    
    rate_limit_optimize: str = "10/minute"
    rate_limit_simulate: str = "300/minute"
    rate_limit_checkout: str = "10/minute"
    rate_limit_login: str = "15/minute"
    # Auth limits are per account, not per address: sixteen people signing up from one
    # address is a normal morning, sixteen attempts on one account is an attack, and one
    # address window cannot tell those apart at any number. The address limiters stay as
    # flood brakes only, at numbers a busy morning cannot reach.
    rate_limit_login_account: str = "10/15minute"
    rate_limit_reset_account: str = "5/15minute"
    rate_limit_register_account: str = "3/15minute"
    rate_limit_auth_ip: str = "200/minute"
    rate_limit_register_ip: str = "60/minute"
    rate_limit_refresh: str = "60/minute"
    # /refresh is keyed on the session, not the address: the browser sends it with an
    # HttpOnly cookie and every visitor behind the studio's proxy shares one address, so an
    # address window is one window for everybody and a burst of refreshes locks out the
    # person behind it. Ten in fifteen minutes is generous for one session - a browser
    # refreshes after a 401, not on a timer - and the 60/minute address limit above stays
    # mounted beside it as the flood brake.
    rate_limit_refresh_session: str = "10/15minute"
    rate_limit_session: str = "300/minute"
    rate_limit_auth: str = "120/minute"

    gumroad_product_permalink: str = "suspensionlab-pro"
    # Gumroad cannot convert a one-time product into a membership product, so
    # replacing a product means publishing a new one with a new id. Both id
    # settings accept a comma-separated list so old and new products stay valid
    # at the same time: unredeemed keys on a retired product and cancellation
    # pings for subscriptions bought on it keep working through the switch.
    # A single id behaves exactly as before; an empty value keeps the
    # permalink fallback above.
    gumroad_product_id: Optional[str] = None          # one id or "id_old,id_new"
    gumroad_team_product_id: Optional[str] = None     # one id or "id_old,id_new"
    gumroad_seller_id: Optional[str] = None            # Gumroad Ping webhook authenticity check
    # Secret from Gumroad Settings > Advanced > "Sign my pings". When it is set,
    # every Ping-URL delivery must carry a valid X-Gumroad-Signature header.
    # Resource-subscription notifications (cancellation, subscription_ended) are
    # not signed by Gumroad; those are authenticated by re-verifying the licence
    # against Gumroad's own API inside the handler.
    gumroad_ping_secret: Optional[str] = None
    jwt_secret_key: Optional[str] = None
    jwt_keys: Optional[str] = None

    # Secrets separated from the JWT signing keys (Pass B): distinct so a JWT
    # leak cannot forge licenses or RelayState, and JWT rotation never
    # invalidates issued licenses. Required in PROD (validate_prod_secrets);
    # non-prod falls back to the JWT key material.
    license_signing_secret: Optional[str] = None
    saml_relay_state_secret: Optional[str] = None

    # Stripe configuration, read lazily by billing routes (never at import).
    stripe_webhook_secret: Optional[str] = None
    stripe_pro_price_id: Optional[str] = None
    stripe_enterprise_price_id: Optional[str] = None
    
    database_url: str = "sqlite+aiosqlite:///./data/suspensionlab.db"
    # Where a reset link points. This is the deployed studio, because the only environment that
    # can send mail is the deployed one; a local run has no provider key and sends nothing.
    # Override with APP_BASE_URL on the api service.
    app_base_url: str = "https://suspensionlab-studio.onrender.com"
    sentry_dsn: str = ""

    # ── Enterprise SSO (OIDC / SAML) ────────────────────────────────────────
    enable_saml_sso: bool = False
    oidc_enabled: bool = False
    oidc_issuer: str = ""                 # e.g. https://idp.example.com/realms/suspensionlab
    oidc_client_id: str = ""
    oidc_client_secret: Optional[str] = None
    oidc_scopes: str = "openid email profile"

    # ── Enterprise SCIM 2.0 provisioning ───────────────────────────────────
    scim_enabled: bool = False
    scim_bearer_token: Optional[str] = None           # IdP presents this as `Authorization: Bearer ...`
    scim_default_team_role: str = "Viewer"

    # ── Data residency (Tier C1) ───────────────────────────────────────────
    data_residency_region: str = "eu-central"   # eu-central | us-east

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("api_key")
    @classmethod
    def check_api_key_strength(cls, v: Optional[str], info) -> Optional[str]:
        if v:
            _validate_secret_strength("api_key", v, info.data.get("environment", "DEV"))
        return v

    @field_validator("scim_bearer_token")
    @classmethod
    def check_scim_token(cls, v: Optional[str], info) -> Optional[str]:
        if info.data.get("scim_enabled"):
            if not v or not v.strip():
                raise ValueError("SCIM is enabled but scim_bearer_token is not configured.")
            _validate_secret_strength("scim_bearer_token", v, info.data.get("environment", "DEV"))
        return v

    @field_validator("oidc_client_secret")
    @classmethod
    def check_oidc_secret(cls, v: Optional[str], info) -> Optional[str]:
        if info.data.get("oidc_enabled"):
            if not v or not v.strip():
                raise ValueError("OIDC is enabled but oidc_client_secret is not configured.")
            _validate_secret_strength("oidc_client_secret", v, info.data.get("environment", "DEV"))
        return v

    @field_validator("database_url")
    @classmethod
    def check_db_url_in_prod(cls, v: str, info) -> str:
        env = info.data.get("environment", "DEV")
        if env == "PROD" and "sqlite" in v:
            raise ValueError("database_url must point to a proper database (e.g., PostgreSQL) in PROD environment, not SQLite.")
        return v

    @property
    def allow_origins_list(self) -> List[str]:
        return [o.strip() for o in self.allow_origins.split(",") if o.strip()]

    @property
    def trusted_proxy_hosts_list(self) -> List[str]:
        env_val = os.environ.get("TRUSTED_PROXY_HOSTS")
        raw = env_val if env_val is not None else self.trusted_proxy_hosts
        return [h.strip() for h in raw.split(",") if h.strip()]

    @property
    def database_url_async(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if "+asyncpg" in url and "sslmode=" in url:
            if "sslmode=verify-full" not in url and "sslmode=verify-ca" not in url:
                url = url.replace("sslmode=", "ssl=")
        return url

settings = Settings()
