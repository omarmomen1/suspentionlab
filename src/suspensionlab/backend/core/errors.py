class AppError(Exception):
    """
    Central error class for structured API errors.
    Allows mapping business logic errors to specific status codes and codes.
    """
    def __init__(self, code: str, message: str, status_code: int = 400):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)

# -- System Errors --
class RedisUnavailableError(AppError):
    def __init__(self, message="Compute plane unavailable"):
        super().__init__("redis_unavailable", message, 503)

class DatabaseUnavailableError(AppError):
    def __init__(self, message="Database not ready"):
        super().__init__("database_unavailable", message, 503)

# -- Security / Auth --
class AuthenticationError(AppError):
    def __init__(self, message="Invalid API key", code="invalid_api_key"):
        # code "auth_required": no credentials were presented at all (the
        # structured 401 AUTH_REQUIRED the Free Sandbox policy requires);
        # code "invalid_api_key": credentials were presented but rejected.
        super().__init__(code, message, 401)

class RevocationWriteFailedError(AppError):
    """503: the session could not be ended because the revocation store refused the write."""

    def __init__(self, message=(
        "Your session could not be ended because the revocation store is unavailable. "
        "Nothing was changed; try again in a moment."
    )):
        super().__init__("revocation_write_failed", message, 503)


class RevocationPartiallyAppliedError(AppError):
    """503: some sessions were ended and the rest were not; do not claim otherwise."""

    def __init__(self, message=(
        "Your session could not be ended safely: some sessions were ended and the rest "
        "were not. Sign in again to be sure."
    )):
        super().__init__("revocation_write_failed_partial", message, 503)


class RateLimitExceededError(AppError):
    def __init__(self, message="Too many requests"):
        super().__init__("rate_limit_exceeded", message, 429)

class ValidationAppError(AppError):
    def __init__(self, message="Validation error"):
        super().__init__("validation_error", message, 422)

# -- Billing & Quotas --
class BillingError(AppError):
    def __init__(self, message="Billing error"):
        super().__init__("billing_error", message, 402)

class QuotaExceededError(AppError):
    def __init__(self, tier: str, limit: int):
        super().__init__(
            "quota_exceeded", 
            f"Queue full. Tier {tier} permits {limit} concurrent jobs.", 
            429
        )

class InvalidPlanError(AppError):
    def __init__(self, plan: str):
        super().__init__("invalid_plan", f"Plan '{plan}' is invalid or requires sales contact.", 400)

class StripeConfigError(AppError):
    def __init__(self, message="Stripe is not configured on this server"):
        super().__init__("stripe_not_configured", message, 500)

class StripeSignatureError(AppError):
    def __init__(self, message="Invalid signature"):
        super().__init__("invalid_stripe_signature", message, 400)

# -- Jobs --
class JobNotFoundError(AppError):
    def __init__(self, message="Job not found or unauthorized"):
        super().__init__("job_not_found", message, 404)
