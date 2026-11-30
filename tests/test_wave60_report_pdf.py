"""Wave 60: the run-label report export is a real PDF (ReportLab), not HTML under a .pdf name."""
import pytest
from httpx import ASGITransport, AsyncClient
from reportlab import rl_config

from suspensionlab.backend.api.main import app
from suspensionlab.backend.services.report_pdf import render_decision_report_pdf
from tests.test_wave9_report_truthfulness import _headers, report_env  # noqa: F401


@pytest.fixture(autouse=True)
def _uncompressed_pdf_streams():
    """Uncompressed page streams make the text fields assertable from the raw bytes."""
    old = rl_config.pageCompression
    rl_config.pageCompression = 0
    yield
    rl_config.pageCompression = old


async def _post(env, body):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/reports/decision_report", json=body, headers=_headers(env))


@pytest.mark.asyncio
async def test_pdf_format_returns_real_pdf_with_hashes_and_build(report_env):
    resp = await _post(report_env, {"run_label": report_env["full_label"], "format": "pdf"})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/pdf")
    assert ".pdf" in resp.headers["content-disposition"]
    body = resp.content
    assert body[:5] == b"%PDF-"
    assert b"%%EOF" in body[-64:]
    for needle in (report_env["full_label"], "w9_result_full", "Build commit", "Provenance of this run", "FW46-01"):
        assert needle.encode() in body, needle
    # Same fingerprints in the headers as the HTML report carries.
    assert resp.headers["X-Result-Hash"] == "w9_result_full"


@pytest.mark.asyncio
async def test_pdf_proposed_report_is_unsigned(report_env):
    resp = await _post(
        report_env,
        {"run_label": report_env["full_label"], "format": "pdf", "approval": {"decision": "PROPOSED", "comment": "Draft."}},
    )
    assert resp.status_code == 200
    assert b"PROPOSED" in resp.content
    assert b"Approved by" not in resp.content
    assert b"Ed25519 signature" not in resp.content
    assert "X-Approval-Signature" not in resp.headers


@pytest.mark.asyncio
async def test_pdf_missing_references_print_not_set(report_env):
    resp = await _post(report_env, {"run_label": report_env["bare_label"], "format": "pdf"})
    assert resp.status_code == 200
    assert resp.content[:5] == b"%PDF-"
    assert b"NOT SET" in resp.content


@pytest.mark.asyncio
async def test_default_format_is_still_html(report_env):
    resp = await _post(report_env, {"run_label": report_env["full_label"]})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")


@pytest.mark.asyncio
async def test_pdf_without_a_run_is_still_422(report_env):
    resp = await _post(report_env, {"format": "pdf"})
    assert resp.status_code == 422


def test_renderer_unescapes_html_and_never_invents_a_build():
    pdf = render_decision_report_pdf(
        {"sim_id": "RUN-X", "vehicle": "A &amp; B", "approval_state": "PROPOSED", "software_build": None}
    )
    assert pdf[:5] == b"%PDF-"
    assert b"A &amp; B" not in pdf and b"A & B" in pdf
    assert b"NOT SET" in pdf
