"""SL-02 follow-up: four more surfaces were gated in the page only.

The first gate suite probed every route with an empty body, which cannot see a
leak: an ungated route answers 422 before any plan check, and that reads the
same as a gate that let the request through to validation. Every case here
posts a body the route actually accepts, so the only 403 in the transcript is
the plan gate and the higher tier has to get past it.

Surfaces, each at the tier its own page promises:
- /api/v1/cae/*                    ENTERPRISE  (app/cae/page.tsx)
- /api/v1/experiments/batch-optimize PRO       (app/optimize/page.tsx)
- /api/v1/reports/{iso2631,decision_report,hydrate,record} PRO (PDFExport.tsx)
- /api/v1/timeline, /api/v1/decisions ENTERPRISE (app/engineering-memory/page.tsx)
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

CAE_TRACE = (
    "time,ddz_s,travel_mm,tire_load\n"
    "0.00,0.000,0.0,3200.0\n"
    "0.01,0.350,0.4,3215.0\n"
    "0.02,0.100,0.2,3205.0\n"
    "0.03,-0.250,-0.3,3185.0\n"
)

CAE_IMPORT = {
    "source_tool": "MSC Adams",
    "version": "Adams 2024.1",
    "solver": "WSTIFF",
    "parameters": {"m_s": 320.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85},
    "raw_trace_csv": CAE_TRACE,
}

QUARTER_CAR = {"params": {}, "profile": {}}

TIMELINE_EVENT = {
    "event_type": "setup_change",
    "title": "Rear spring rate +10 N/mm",
    "description": "Raised rear spring rate to move the balance forward at turn-in.",
}

DECISION = {
    "question": "Should the rear spring rate increase by 10 N/mm for the next test?",
    "context": {"vehicle": "CAR-2026-07", "track": "ref-flat-skidpad-40m"},
    "candidates": [{"id": "A", "k_s_rear": 25000}, {"id": "B", "k_s_rear": 35000}],
    "selected_option": {"id": "B", "k_s_rear": 35000},
    "reason": "Lower understeer gradient at the same ride height.",
    "tradeoffs": [{"id": "rear_grip", "direction": "reduced"}],
    "simulation_evidence": {"run_ids": ["SL-TEST-1"], "kpis": {"understeer_deg_per_g": 1.9}},
    "telemetry_evidence": {"session": "none", "residual_rms": None},
    "validation_evidence": {"rig": "none", "constraint_checks": "pass"},
}

# (method, path, body, minimum plan, the page that promises it)
CASES = [
    ("post", "/api/v1/cae/import", CAE_IMPORT, "ENTERPRISE", "app/cae/page.tsx"),
    ("post", "/api/v1/cae/compare-solver", {"import_payload": CAE_IMPORT}, "ENTERPRISE", "app/cae/page.tsx"),
    ("post", "/api/v1/cae/export/adams_adm", {}, "ENTERPRISE", "app/cae/page.tsx"),
    ("post", "/api/v1/experiments/batch-optimize", {}, "PRO", "app/optimize/page.tsx"),
    ("post", "/api/v1/reports/iso2631", QUARTER_CAR, "PRO", "components/PDFExport.tsx"),
    ("post", "/api/v1/reports/decision_report", {}, "PRO", "components/PDFExport.tsx"),
    ("get", "/api/v1/reports/hydrate/latest", None, "PRO", "components/PDFExport.tsx"),
    ("get", "/api/v1/reports/record/nonexistent-report", None, "PRO", "components/PDFExport.tsx"),
    ("get", "/api/v1/timeline", None, "ENTERPRISE", "app/engineering-memory/page.tsx"),
    ("get", "/api/v1/decisions", None, "ENTERPRISE", "app/engineering-memory/page.tsx"),
    ("post", "/api/v1/timeline/events", TIMELINE_EVENT, "ENTERPRISE", "app/engineering-memory/page.tsx"),
    ("post", "/api/v1/decisions", DECISION, "ENTERPRISE", "app/engineering-memory/page.tsx"),
]


def _client(plan: str) -> TestClient:
    user = UserContext(
        user_id="00000000-0000-0000-0000-0000000000ff",
        plan=plan,
        email=f"gate2-{plan.lower()}@suspensionlab.test",
        name="Gate Probe",
        onboarding_complete=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


def _call(client: TestClient, method: str, path: str, body):
    if method == "get":
        return client.get(path)
    return client.post(path, json=body if body is not None else {})


@pytest.mark.parametrize("method,path,body,minimum,page", CASES, ids=[c[1] for c in CASES])
def test_free_account_is_refused(method, path, body, minimum, page):
    client = _client(PlanTier.FREE.value)
    try:
        response = _call(client, method, path, body)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 403, (
        f"{path}: {response.status_code} {response.text[:200]} (page {page} promises {minimum})"
    )
    assert minimum in response.json()["detail"], response.text[:200]


@pytest.mark.parametrize("method,path,body,minimum,page", CASES, ids=[c[1] for c in CASES])
def test_the_tier_the_page_promises_gets_through(method, path, body, minimum, page):
    client = _client(PlanTier.PRO.value if minimum == "PRO" else PlanTier.ENTERPRISE.value)
    try:
        response = _call(client, method, path, body)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    # 200 is the happy path; 4xx/5xx from the handler or from business rules
    # still prove the plan gate let the request through. Only 401/403 do not.
    assert response.status_code not in (401, 403), (
        f"{path} as {minimum}: {response.status_code} {response.text[:200]}"
    )


@pytest.mark.parametrize(
    "method,path,body,minimum,page",
    [c for c in CASES if c[3] == "ENTERPRISE"],
    ids=[c[1] for c in CASES if c[3] == "ENTERPRISE"],
)
def test_pro_is_refused_on_the_enterprise_surfaces(method, path, body, minimum, page):
    client = _client(PlanTier.PRO.value)
    try:
        response = _call(client, method, path, body)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 403, f"{path} as PRO: {response.status_code} {response.text[:200]}"
    assert "ENTERPRISE" in response.json()["detail"]


def test_cae_import_actually_runs_for_enterprise():
    """The ENTERPRISE caller must get a real normalized dataset, not a 403."""
    client = _client(PlanTier.ENTERPRISE.value)
    try:
        response = client.post("/api/v1/cae/import", json=CAE_IMPORT)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 200, response.text[:300]
    body = response.json()
    assert body["identity"]["source_tool"] == "MSC Adams"
    assert body["time_s"] == [0.0, 0.01, 0.02, 0.03]
    assert len(body["ddz_s"]) == 4


def test_iso2631_report_renders_for_pro():
    client = _client(PlanTier.PRO.value)
    try:
        response = client.post("/api/v1/reports/iso2631", json=QUARTER_CAR)
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert response.status_code == 200, response.text[:300]
    assert "ISO 2631" in response.text or "<html" in response.text.lower()
