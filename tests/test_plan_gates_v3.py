"""SL-02 follow-up 2: the AI engineer, the experiment runner and the 14-DOF
engine on the setup-engineering router were reachable by a FREE account.

His call on 2 Dec: ai/chat, ai/tools/execute and experiments/run are Pro. The
setup-engineering routes that execute the production 14-DOF engine follow the
same tier as /lapsim/run, which is Pro.

Bodies are the ones each route accepts. An ungated route answers 422 before any
plan check, so an empty-body probe cannot tell the two apart.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

CASES = [
    (
        "post",
        "/api/v1/ai/chat",
        {"problem": "Front understeer at turn-in on a slow corner. What should I change first?"},
        "app/ai-engineer/page.tsx",
    ),
    (
        "post",
        "/api/v1/ai/tools/execute",
        {"tool_name": "compute_steady_state", "arguments": {}},
        "app/ai-engineer/page.tsx",
    ),
    (
        "post",
        "/api/v1/experiments/run",
        {"question": "What happens if I raise the front ARB stiffness by 10 percent?"},
        "app/experiment/page.tsx",
    ),
    ("post", "/api/v1/setup-engineering/simulate", {}, "app/setup-engineering/page.tsx"),
    ("post", "/api/v1/setup-engineering/validate-holdout", {}, "app/setup-engineering/page.tsx"),
    ("post", "/api/v1/setup-engineering/execute-workflow", {}, "app/setup-engineering/page.tsx"),
]

IDS = [c[1] for c in CASES]


def _client(plan: str) -> TestClient:
    user = UserContext(
        user_id="00000000-0000-0000-0000-0000000000aa",
        plan=plan,
        email=f"gate3-{plan.lower()}@suspensionlab.test",
        name="Gate Probe",
        onboarding_complete=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("method,path,body,page", CASES, ids=IDS)
def test_free_account_is_refused(method, path, body, page):
    client = _client(PlanTier.FREE.value)
    try:
        response = client.post(path, json=body)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 403, (
        f"{path}: {response.status_code} {response.text[:200]} (page {page} promises PRO)"
    )
    assert "PRO" in response.json()["detail"], response.text[:200]


@pytest.mark.parametrize("method,path,body,page", CASES, ids=IDS)
def test_pro_gets_through(method, path, body, page):
    client = _client(PlanTier.PRO.value)
    try:
        response = client.post(path, json=body)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    # A handler or business-rule answer still proves the gate let the request
    # through. Only 401 and 403 mean the plan blocked it.
    assert response.status_code not in (401, 403), (
        f"{path} as PRO: {response.status_code} {response.text[:200]}"
    )


def test_the_ai_tool_catalogue_stays_open_to_everyone():
    """Gating chat and tool execution must not hide the catalogue the UI lists."""
    client = _client(PlanTier.FREE.value)
    try:
        response = client.get("/api/v1/ai/tools")
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 200, response.text[:200]


# ─────────────────────────────────────────────────────────────────────────────
# A deployment without the Stanford reference trace answered a generic 500 for
# every plan on these three routes. It now says what is missing.
# ─────────────────────────────────────────────────────────────────────────────

SETUP_ENGINE_PATHS = [c[1] for c in CASES if "setup-engineering" in c[1]]


@pytest.mark.parametrize("path", SETUP_ENGINE_PATHS)
def test_missing_reference_dataset_is_a_503_that_says_so(path, monkeypatch, tmp_path):
    from suspensionlab.backend.services.phase3l_setup_engineering_service import (
        Phase3LSetupEngineeringService,
    )

    monkeypatch.setattr(Phase3LSetupEngineeringService, "DATASET_PATH", tmp_path / "absent.csv")
    client = _client(PlanTier.PRO.value)
    try:
        response = client.post(path, json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 503, f"{path}: {response.status_code} {response.text[:200]}"
    assert "Reference dataset not installed" in response.json()["detail"]


@pytest.mark.parametrize("path", SETUP_ENGINE_PATHS)
def test_free_account_still_gets_403_not_503_when_dataset_missing(path, monkeypatch, tmp_path):
    from suspensionlab.backend.services.phase3l_setup_engineering_service import (
        Phase3LSetupEngineeringService,
    )

    monkeypatch.setattr(Phase3LSetupEngineeringService, "DATASET_PATH", tmp_path / "absent.csv")
    client = _client(PlanTier.FREE.value)
    try:
        response = client.post(path, json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 403, f"{path}: {response.status_code} {response.text[:200]}"


@pytest.mark.parametrize("path", SETUP_ENGINE_PATHS)
def test_present_dataset_passes_the_check(path, monkeypatch, tmp_path):
    from suspensionlab.backend.services.phase3l_setup_engineering_service import (
        Phase3LSetupEngineeringService,
    )

    present = tmp_path / "present.csv"
    present.write_text("t_s\n0.0\n")
    monkeypatch.setattr(Phase3LSetupEngineeringService, "DATASET_PATH", present)
    client = _client(PlanTier.PRO.value)
    try:
        response = client.post(path, json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code != 503, f"{path}: {response.status_code} {response.text[:200]}"
