"""Wave 66: a quarter-car run snapshotted by the real run-artifact path exports a PDF, and the model-validity
score is never printed as telemetry correlation."""
import uuid
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.physics.model_validity import assess_quarter_car
from tests.test_wave9_report_truthfulness import _headers, report_env  # noqa: F401

DEFAULTS = {"m_s": 300.0, "m_u": 35.0, "k_s": 25000.0, "c_s": 2050.0, "k_t": 200000.0}


async def _add_quarter_car_run(env, telemetry_ref=None):
    """Same model_validity the run snapshot stores: assess_quarter_car(params).to_dict()."""
    from sqlalchemy import select

    async with SessionLocal() as db:
        full = (await db.execute(select(SimulationRun).where(SimulationRun.label == env["full_label"]))).scalar_one()
        label = f"RUN-W66QC-{uuid.uuid4().hex[:6].upper()}"
        db.add(SimulationRun(
            id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 600000, label=label,
            user_id=full.user_id, team_id=full.team_id, simulation_type="quarter_car",
            title="SIMULATE_QUARTER run", vehicle_ref="VEHICLE-006", setup_ref="REV-01", track_ref="STEP",
            tire_ref=None, telemetry_ref=telemetry_ref, params=DEFAULTS, result={"rms_body_accel_wk": 0.342},
            model_validity=assess_quarter_car(DEFAULTS).to_dict(),
            software_version="2.0.0", physics_version="2.0.0", solver_version="scipy",
            params_hash="w66_p", result_hash="w66_r", created_at=datetime.now(timezone.utc),
        ))
        await db.commit()
    return label


async def _post(env, body):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/reports/decision_report", json=body, headers=_headers(env))


@pytest.mark.asyncio
async def test_quarter_car_run_exports_pdf(report_env):
    label = await _add_quarter_car_run(report_env)
    resp = await _post(report_env, {"run_label": label, "format": "pdf"})
    assert resp.status_code == 200, resp.text
    assert resp.content[:5] == b"%PDF-"


@pytest.mark.asyncio
async def test_model_validity_score_is_not_reported_as_telemetry_correlation(report_env):
    label = await _add_quarter_car_run(report_env)
    resp = await _post(report_env, {"run_label": label, "format": "html"})
    assert resp.status_code == 200, resp.text
    cell = resp.text.split("Hold-out Correlation")[1][:200]
    assert "56.2" not in cell
    assert "None (Unvalidated)" in cell


@pytest.mark.asyncio
async def test_proposed_pdf_does_not_need_the_signing_key(report_env, monkeypatch):
    """Hypothesis for the production 500 (unconfirmed, no server logs): the route fetched the Ed25519 authority
    key for every report and then discarded it unless APPROVED, and that lookup fails closed when the key is not
    configured. A PROPOSED export must work without it; an APPROVED one must still fail closed."""
    from suspensionlab.backend.services import report_service

    def _no_key():
        raise RuntimeError("no Ed25519 authority key configured")

    monkeypatch.setattr(report_service, "get_authority_ed25519_keypair", _no_key)
    label = await _add_quarter_car_run(report_env)
    resp = await _post(report_env, {"run_label": label, "format": "pdf"})
    assert resp.status_code == 200, resp.text
    assert resp.content[:5] == b"%PDF-"
    assert b"Ed25519 signature" not in resp.content


@pytest.mark.asyncio
async def test_pdf_render_failure_returns_a_safe_stage_code(report_env, monkeypatch, caplog):
    """The next production failure must be diagnosable: stage code + exception class, never the message or a stack."""
    from suspensionlab.backend.services import report_pdf

    def _boom(_fields):
        raise ValueError("secret internal detail /var/task/x.py")

    monkeypatch.setattr(report_pdf, "render_decision_report_pdf", _boom)
    label = await _add_quarter_car_run(report_env)
    with caplog.at_level("ERROR"):
        resp = await _post(report_env, {"run_label": label, "format": "pdf"})
    assert resp.status_code == 500
    detail = resp.json()["detail"]
    assert "PDF_RENDER" in detail and "ValueError" in detail
    assert "secret internal detail" not in resp.text and "/var/task" not in resp.text
    assert any("decision_report_failed stage=PDF_RENDER exc_type=ValueError" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_missing_signing_key_for_an_approval_reports_signing_key_stage(report_env, monkeypatch):
    from suspensionlab.backend.services import report_service

    def _no_key():
        raise RuntimeError("no Ed25519 authority key configured")

    monkeypatch.setattr(report_service, "get_authority_ed25519_keypair", _no_key)
    resp = await _post(
        report_env,
        {"run_label": report_env["full_label"], "format": "pdf",
         "approval": {"decision": "APPROVED_FOR_TEST_TRACK", "comment": "ok"}},
    )
    assert resp.status_code == 500, resp.text
    assert "SIGNING_KEY" in resp.json()["detail"] and "RuntimeError" in resp.json()["detail"]
    assert "authority key configured" not in resp.text
