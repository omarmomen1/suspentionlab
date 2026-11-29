"""Wave 14: SAML / SSO / SCIM routers carry a rate limit (credential and token brute force)."""
from suspensionlab.backend.api.routes import saml_routes, scim_routes, sso_routes
from suspensionlab.backend.security.rate_limit import RateLimiter


def _keys(router):
    return [d.dependency.limit_config_key for d in router.dependencies if isinstance(d.dependency, RateLimiter)]


def test_sso_family_routers_are_rate_limited():
    assert _keys(saml_routes.router) == ["rate_limit_login"]
    assert _keys(sso_routes.router) == ["rate_limit_login"]
    assert _keys(scim_routes.router) == ["rate_limit_auth"]
