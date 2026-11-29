"""SL-02: the ApexSim compute surface is server-side gated, not just badged.

The UI shows PRO badges on the ApexSim panels. Before this wave the server had
no plan check, so a FREE account could call every compute route directly.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

PREFIX = "/api/v2/apexsim"
VEHICLE = {"preset_id": "preset-fsae-300kg"}
SKIDPAD = {"preset_id": "ref-flat-skidpad-40m"}
CONSTRAINTS = {
    "min_ground_clearance_m": 0.010,
    "min_bumpstop_headroom_m": -0.05,
    "min_understeer_deg_per_g": -3.0,
}

POST_ROUTES = {
    "simulate": {"vehicle": VEHICLE, "track": SKIDPAD},
    "compare": {"vehicle": VEHICLE, "track": SKIDPAD, "setup_a": {}, "setup_b": {}},
    "sensitivity": {
        "vehicle": VEHICLE,
        "track": SKIDPAD,
        "constraints": CONSTRAINTS,
        "candidate": {},
    },
    "tire/parse": {"tir_text": "SLICE 1\n"},
    "telemetry/diagnose": {
        "vehicle": VEHICLE,
        "telemetry_csv": "distance_m,speed_ms\n0,30\n10,31\n20,32\n",
    },
}


def _client(plan: str) -> TestClient:
    user = UserContext(
        user_id="00000000-0000-0000-0000-0000000000aa",
        plan=plan,
        email=f"{plan.lower()}@suspensionlab.test",
        name=f"{plan} Engineer",
        onboarding_complete=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    return TestClient(app)


@pytest.fixture()
def free_client():
    client = _client(PlanTier.FREE.value)
    yield client
    app.dependency_overrides.pop(verify_api_key, None)


@pytest.fixture()
def pro_client():
    client = _client(PlanTier.PRO.value)
    yield client
    app.dependency_overrides.pop(verify_api_key, None)


@pytest.mark.parametrize("route", sorted(POST_ROUTES))
def test_free_account_gets_403_on_every_compute_route(free_client, route):
    response = free_client.post(f"{PREFIX}/{route}", json=POST_ROUTES[route])
    assert response.status_code == 403, f"{route}: {response.status_code} {response.text}"
    assert "PRO" in response.json()["detail"]


def test_presets_stay_public_for_free_accounts(free_client):
    response = free_client.get(f"{PREFIX}/presets")
    assert response.status_code == 200, response.text
    assert response.json()["vehicles"]


def test_pro_account_is_not_blocked(pro_client):
    response = pro_client.post(f"{PREFIX}/simulate", json={"vehicle": VEHICLE, "track": SKIDPAD})
    assert response.status_code == 200, response.text
