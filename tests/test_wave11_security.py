"""Wave 11: security regression tests (unauthenticated surface, error handling)."""
import re

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app

# Routes that are public by design. Anything else answering without credentials is a finding.
PUBLIC_BY_DESIGN = {
    "/", "/health", "/ready", "/solvers", "/trust", "/docs/api-reference.pdf",
    "/telemetry/csv-template", "/auth/status", "/auth/clear-cookie", "/auth/login",
    "/auth/register", "/auth/refresh", "/auth/forgot-password", "/auth/reset-password",
    "/auth/sso/providers", "/auth/sso/login", "/auth/sso/callback", "/auth/saml/metadata",
    "/auth/saml/login", "/auth/saml/acs", "/apexsim/presets", "/trials/register",
    "/trials/questions", "/billing/webhooks/stripe", "/billing/gumroad/ping",
    "/reports/{token}", "/billing/portal",
}


def _norm(path: str) -> str:
    return re.sub(r"^/api/v[12]", "", path)


def test_telemetry_stats_and_replay_status_require_auth():
    with TestClient(app, raise_server_exceptions=False) as c:
        for path in ("/api/v1/telemetry/stats", "/api/v1/telemetry/replay/status", "/telemetry/stats"):
            assert c.get(path).status_code == 401, path


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/v1/telemetry/stats"),
    ("POST", "/api/v1/simulate"),
    ("GET", "/api/v1/profiles"),
    ("GET", "/api/v1/runs"),
    ("POST", "/api/v1/export/adams"),
    ("GET", "/api/v1/usage"),
])
def test_core_routes_reject_anonymous(method, path):
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.request(method, path, json={} if method != "GET" else None)
        assert r.status_code in (401, 403), (path, r.status_code)


def test_no_unlisted_route_answers_anonymous_gets_200():
    """Every GET that returns 200 with no credentials must be on the public-by-design list."""
    sch = app.openapi()
    leaks = []
    with TestClient(app, raise_server_exceptions=False) as c:
        for path, ops in sch["paths"].items():
            if "get" not in ops or "{" in path or path.endswith(".pdf"):
                continue
            if c.get(path).status_code == 200 and _norm(path) not in PUBLIC_BY_DESIGN:
                leaks.append(path)
    assert not leaks, f"anonymous 200 on routes not marked public by design: {leaks}"
