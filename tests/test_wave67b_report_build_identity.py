"""Wave 67b - the report names the build it came from, from the same source /health uses.

The decision report is the document whose job is to say which code produced a number, and it
printed "Build commit UNSET" three times a page on every run while /health was already
publishing the commit the image was built from. One resolver for both, pinned here.

Pins:
1. The commit recorded in the image at build time is used when no environment names one.
2. The platform commit variable (RENDER_GIT_COMMIT) is read.
3. The report and /health agree, and the rendered report carries no UNSET.
4. A build id stored on the run still wins over both.
"""

import base64
import re
import uuid
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.services import build_id as build_id_module
from suspensionlab.backend.services import build_identity as build_identity_module
from tests.test_wave9_report_truthfulness import _headers, report_env  # noqa: F401

IMAGE_COMMIT = "0123456789abcdef0123456789abcdef01234567"
DEPLOY_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
STORED_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"


def _pdf_text(content: bytes) -> str:
    """The strings actually drawn on the page (reportlab writes ASCII85 + Flate streams)."""
    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", content, re.S):
        raw = match.group(1).strip()
        body = raw[2:] if raw.startswith(b"<~") else raw
        body = body[:-2] if body.endswith(b"~>") else body
        try:
            chunks.append(zlib.decompress(base64.a85decode(re.sub(rb"\s", b"", body))))
            continue
        except Exception:
            pass
        try:
            chunks.append(zlib.decompress(raw))
        except zlib.error:
            chunks.append(raw)
    drawn = b" ".join(chunks)
    strings = re.findall(rb"\((?:\\.|[^()\\])*\)", drawn)
    body = b" ".join(s[1:-1] for s in strings)
    body = body.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
    return body.decode("latin-1")


def _no_env(monkeypatch):
    for name in build_identity_module._COMMIT_ENV_CHAIN:
        monkeypatch.delenv(name, raising=False)


def _no_file(monkeypatch):
    monkeypatch.setattr(build_identity_module, "_BUILD_COMMIT_FILE", Path("/nonexistent/BUILD_COMMIT"))


def _baked_file(monkeypatch, tmp_path, value=IMAGE_COMMIT):
    path = tmp_path / "BUILD_COMMIT"
    path.write_text(value + "\n")
    monkeypatch.setattr(build_identity_module, "_BUILD_COMMIT_FILE", path)
    return path


def test_the_commit_baked_into_the_image_is_used(tmp_path, monkeypatch):
    """The image writes BUILD_COMMIT at build time. No environment variable may be needed."""
    _baked_file(monkeypatch, tmp_path)
    _no_env(monkeypatch)
    assert build_id_module.resolve_build_id() == IMAGE_COMMIT


def test_the_platform_commit_variable_is_read(monkeypatch):
    """RENDER_GIT_COMMIT is the name a Render deploy actually sets."""
    _no_file(monkeypatch)
    _no_env(monkeypatch)
    monkeypatch.setenv("RENDER_GIT_COMMIT", DEPLOY_COMMIT)
    assert build_id_module.resolve_build_id() == DEPLOY_COMMIT


def test_nothing_known_still_says_unset(monkeypatch):
    """The honest fallback is unchanged: no invented release id, ever."""
    _no_file(monkeypatch)
    _no_env(monkeypatch)
    assert build_id_module.resolve_build_id() == "UNSET"


@pytest.mark.asyncio
async def test_report_and_health_name_the_same_build(report_env, tmp_path, monkeypatch):  # noqa: F811
    _baked_file(monkeypatch, tmp_path)
    _no_env(monkeypatch)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health = await client.get("/health")
        assert health.status_code == 200, health.text
        published = health.json()["build"]["commit"]
        assert published == IMAGE_COMMIT
        resp = await client.post(
            "/reports/decision_report",
            json={"simulation_id": report_env["full_label"], "approval": {"decision": "PROPOSED"}},
            headers=_headers(report_env),
        )
    assert resp.status_code == 200, resp.text
    assert IMAGE_COMMIT in resp.text, "the report did not name the build the image was built from"
    assert "UNSET" not in resp.text, "the report still says UNSET with a known build"


@pytest.mark.asyncio
async def test_the_pdf_names_the_build_too(report_env, tmp_path, monkeypatch):  # noqa: F811
    _baked_file(monkeypatch, tmp_path)
    _no_env(monkeypatch)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/reports/decision_report",
            json={"simulation_id": report_env["full_label"], "format": "pdf",
                  "approval": {"decision": "PROPOSED"}},
            headers=_headers(report_env),
        )
    assert resp.status_code == 200, resp.text
    text = _pdf_text(resp.content)
    assert IMAGE_COMMIT in text
    assert "UNSET" not in text


@pytest.mark.asyncio
async def test_a_stored_build_id_still_wins(report_env, tmp_path, monkeypatch):  # noqa: F811
    """A run that recorded its own build keeps it: stored provenance is not overridden."""
    _baked_file(monkeypatch, tmp_path)
    _no_env(monkeypatch)
    from sqlalchemy import select

    async with SessionLocal() as db:
        full = (await db.execute(
            select(SimulationRun).where(SimulationRun.label == report_env["full_label"])
        )).scalar_one()
        label = f"RUN-W67BID-{uuid.uuid4().hex[:6].upper()}"
        db.add(SimulationRun(
            id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 690000, label=label,
            user_id=full.user_id, team_id=full.team_id, simulation_type="quarter_car",
            vehicle_ref="FW46-01", tire_ref="TIRE-SOFT-C3",
            params={"m_s": 250.0}, result={"rms_body_accel_wk": 0.35},
            model_validity={"status": "UNVALIDATED", "score": None},
            software_version="2.0.0", physics_version="2.0.0", solver_version="scipy",
            git_build_id=STORED_COMMIT,
            params_hash="w67b_p", result_hash="w67b_r", created_at=datetime.now(timezone.utc),
        ))
        await db.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/reports/decision_report",
            json={"simulation_id": label, "approval": {"decision": "PROPOSED"}},
            headers=_headers(report_env),
        )
    assert resp.status_code == 200, resp.text
    assert STORED_COMMIT in resp.text
