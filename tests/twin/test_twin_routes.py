"""The Twin surface refuses anonymous callers, including the parameter catalogue.

`GET /twin/parameters` returns no physics and no customer data - it is a list of field names,
units and plausible ranges. It was still answering an anonymous request with 200, which the
repository's anonymous-GET guard correctly flags: a route that answers without credentials is a
route nobody can reason about later, whatever it happens to return today.

The catalogue is not public by design. Nothing needs it before sign-in: the page that renders it
sits behind the studio, and the form it builds submits to an endpoint that already requires auth.
So the fix is the dependency, not a line in PUBLIC_BY_DESIGN.

The router is mounted here on a bare app rather than on the production one: the production app's
lifespan issues Postgres-only SET statements, so a test that boots it cannot run on the sqlite
scratch database used locally. What this pins is the property that regressed - the router's own
dependencies refuse a caller with no credentials - on both mounts it carries. The whole-app check
is tests/test_wave11_security.py::test_no_unlisted_route_answers_anonymous_gets_200.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from suspensionlab.backend.api.exceptions import register_exception_handlers
from suspensionlab.backend.api.routes.twin_lap_routes import router as twin_router


@pytest.fixture(scope="module")
def anonymous_client():
    app = FastAPI()
    # The production app maps AppError to a JSON 401 through these handlers; without them the
    # dependency's AuthenticationError surfaces as a 500 and the test would be asserting the
    # absence of a handler rather than the presence of the gate.
    register_exception_handlers(app)
    app.include_router(twin_router, prefix="/api/v1")
    app.include_router(twin_router)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.mark.parametrize("path", ["/api/v1/twin/parameters", "/twin/parameters"])
def test_parameter_catalogue_refuses_anonymous(anonymous_client, path):
    response = anonymous_client.get(path)
    assert response.status_code in (401, 403), (path, response.status_code)


@pytest.mark.parametrize("path", ["/api/v1/twin/analyse", "/twin/analyse"])
def test_analyse_refuses_anonymous(anonymous_client, path):
    """The solver route was already gated; this pins it so a later refactor cannot drop the gate."""
    response = anonymous_client.post(path, json={})
    assert response.status_code in (401, 402, 403), (path, response.status_code)
