"""SL-02: every v1 compute router that backs a PRO/ENTERPRISE-gated studio
enforces the plan on the server, not only in the React tree.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

# route -> (method, minimum plan the UI advertises)
GATED = {
    "/api/v1/telemetry/compare-model": ("post", "PRO"),
    "/api/v1/sensitivity": ("post", "PRO"),
    "/api/v1/lapsim/run": ("post", "PRO"),
    "/api/v1/optimize": ("post", "PRO"),
    "/api/v1/kinematics/optimize": ("post", "PRO"),
    "/api/v1/kinematics/export": ("post", "PRO"),
    # Wave 7: Adams/Simulink decks are a Team Pass and above capability, which
    # in this codebase is plan level 2 (TEAM and ENTERPRISE share it).
    "/api/v1/export/simulink": ("post", "ENTERPRISE"),
    "/api/v1/export/adams": ("post", "ENTERPRISE"),
    "/api/v1/twins": ("post", "ENTERPRISE"),
}


def _client(plan: str) -> TestClient:
    user = UserContext(
        user_id="00000000-0000-0000-0000-0000000000bb",
        plan=plan,
        email=f"gate-{plan.lower()}@suspensionlab.test",
        name="Gate Probe",
        onboarding_complete=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    return TestClient(app)


@pytest.fixture()
def free_client():
    client = _client(PlanTier.FREE.value)
    yield client
    app.dependency_overrides.pop(verify_api_key, None)


@pytest.mark.parametrize("path", sorted(GATED))
def test_free_account_is_refused_on_every_gated_v1_route(free_client, path):
    method, minimum = GATED[path]
    response = getattr(free_client, method)(path, json={})
    assert response.status_code == 403, f"{path}: {response.status_code} {response.text[:200]}"
    assert minimum in response.json()["detail"]


@pytest.mark.parametrize("path", sorted(GATED))
def test_pro_account_gets_past_the_pro_gates(path):
    if GATED[path][1] != "PRO":
        pytest.skip("ENTERPRISE route: covered by the free-account assertion")
    client = _client(PlanTier.PRO.value)
    try:
        response = getattr(client, GATED[path][0])(path, json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    # Anything but 403/401 means the plan gate let the request through to
    # validation or the handler (bodies here are intentionally empty).
    assert response.status_code not in (401, 403), f"{path}: {response.status_code} {response.text[:200]}"


@pytest.mark.parametrize("path", ["/api/v1/export/simulink", "/api/v1/export/adams"])
def test_pro_is_refused_on_the_cae_export_decks(path):
    """Wave 7: PRO must not reach Adams/Simulink export; the UI copy says Team."""
    client = _client(PlanTier.PRO.value)
    try:
        response = client.post(path, json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 403, f"{path}: {response.status_code} {response.text[:200]}"
    assert "ENTERPRISE" in response.json()["detail"]


@pytest.mark.parametrize("path", ["/api/v1/export/simulink", "/api/v1/export/adams"])
@pytest.mark.parametrize("plan", [PlanTier.TEAM.value, PlanTier.ENTERPRISE.value])
def test_team_and_enterprise_reach_the_cae_export_decks(path, plan):
    client = _client(plan)
    try:
        response = client.post(path, json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code not in (401, 403), f"{path} as {plan}: {response.status_code} {response.text[:200]}"
