"""OEM wave 2 proofs: SL-04 audit ledger on TEAM, SL-16 FMU validation, SL-10 ride domain."""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier


def _user(plan: str, **kw) -> UserContext:
    return UserContext(
        user_id=str(uuid.uuid4()),
        plan=plan,
        email=f"{plan.lower()}-{uuid.uuid4().hex[:6]}@suspensionlab.test",
        name="Wave Two Probe",
        onboarding_complete=True,
        **kw,
    )


def _client(user: UserContext) -> TestClient:
    app.dependency_overrides[verify_api_key] = lambda: user
    return TestClient(app)


# ── SL-04 ───────────────────────────────────────────────────────────────────
def test_team_is_a_plan_tier():
    assert PlanTier.TEAM.value == "TEAM"


def test_audit_ledger_admits_a_team_pass_account():
    from suspensionlab.backend.api.routes.audit_routes import _require_enterprise

    _require_enterprise(_user(PlanTier.TEAM.value), "Audit logs")  # must not raise


def test_audit_ledger_refuses_free_and_explains_why():
    from fastapi import HTTPException

    from suspensionlab.backend.api.routes.audit_routes import _require_enterprise

    with pytest.raises(HTTPException) as exc:
        _require_enterprise(_user(PlanTier.FREE.value), "Audit logs")
    assert exc.value.status_code == 403
    assert "AUDIT_READ" in exc.value.detail or "Enterprise" in exc.value.detail


def test_org_admin_holds_audit_read():
    admin = _user(PlanTier.TEAM.value, organization_id=str(uuid.uuid4()), org_role="ORG_ADMIN")
    assert admin.can("audit:read") or admin.can("AUDIT_READ")


def test_audit_logs_endpoint_answers_200_for_team_account():
    client = _client(_user(PlanTier.TEAM.value))
    try:
        res = client.get("/api/v1/audit/logs")
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_recording_a_run_writes_an_audit_event(monkeypatch):
    """Every stored run must leave a verifiable ledger block (SL-04)."""
    from suspensionlab.backend.api.routes import run_routes
    from suspensionlab.backend.security import audit as audit_module

    captured: list[dict] = []

    async def fake_create_run_from_job(*args, **kwargs):
        return {"label": "RUN-TEST-001", "id": "rid", "seq": 1, "params_hash": "p", "result_hash": "r"}

    async def fake_record_audit_event(**kwargs):
        captured.append(kwargs)

    monkeypatch.setattr(run_routes.run_artifacts, "create_run_from_job", fake_create_run_from_job)
    monkeypatch.setattr(audit_module, "record_audit_event", fake_record_audit_event)

    client = _client(_user(PlanTier.ENTERPRISE.value))
    try:
        res = client.post("/api/v1/runs", json={"job_id": "job-1", "title": "Wave 2 proof"})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)

    assert res.status_code == 201, res.text
    assert captured, "no audit event was recorded for a stored run"
    assert captured[0]["event_type"] == "RUN_RECORDED"
    assert captured[0]["artifact_id"] == "RUN-TEST-001"


# ── SL-16 ───────────────────────────────────────────────────────────────────
def test_fmu_export_rejects_an_empty_body_with_422():
    client = _client(_user(PlanTier.ENTERPRISE.value, is_admin=True))
    try:
        res = client.post("/api/v1/export/fmu", json={})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert res.status_code == 422, f"{res.status_code}: {res.text[:300]}"
    body = res.json()
    assert body["status"] == 422
    assert "model" in str(body.get("errors", [])), body


def test_fmu_export_accepts_a_valid_contract():
    client = _client(_user(PlanTier.ENTERPRISE.value, is_admin=True))
    try:
        res = client.post("/api/v1/export/fmu", json={"model": "quarter_car"})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
    assert res.status_code != 422, res.text[:300]
    assert res.status_code != 403, res.text[:300]


# ── SL-10 ───────────────────────────────────────────────────────────────────
def test_default_quarter_car_setup_is_inside_the_validated_domain():
    from suspensionlab.backend.services.ride_domain import assess_ride_domain

    # The stock /quarter-car defaults after SL-10 calibration.
    result = assess_ride_domain({"m_s": 300.0, "k_s": 25000.0, "c": 2050.0, "MR": 0.85})
    assert result["status"] == "pass", result["detail"]


def test_out_of_domain_setup_is_flagged_not_silently_accepted():
    from suspensionlab.backend.services.ride_domain import assess_ride_domain

    assert assess_ride_domain({"m_s": 300.0, "k_s": 25000.0, "c": 9000.0, "MR": 0.85})["status"] == "fail"
    assert assess_ride_domain({"m_s": 300.0, "k_s": 900000.0, "c": 2050.0, "MR": 0.85})["status"] == "fail"


def test_validity_route_includes_the_domain_check():
    client = _client(_user(PlanTier.PRO.value))
    res = client.post(
        "/api/v1/models/validity",
        json={"model": "quarter_car", "params": {"m_s": 300.0, "k_s": 25000.0, "c": 2050.0, "MR": 0.85}},
    )
    app.dependency_overrides.pop(verify_api_key, None)
    assert res.status_code == 200, res.text
    names = [c["label"] for c in res.json()["checks"]]
    assert "Validated ride domain" in names
