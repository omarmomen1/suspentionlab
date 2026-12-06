"""/health and /ready publish only commit, build time and core status."""
import pytest
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, patch

from suspensionlab.backend.services import build_identity as bi
from suspensionlab.backend.api.main import app

SHA = "56040cee439e142a1c75872f76da4eeae097ab93"


def _clear(monkeypatch):
    for n in bi._COMMIT_ENV_CHAIN:
        monkeypatch.delenv(n, raising=False)


def test_commit_prefers_explicit_then_render(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("RENDER_GIT_COMMIT", SHA.upper())
    assert bi.build_identity()["commit"] == SHA
    monkeypatch.setenv("GIT_COMMIT", "a" * 40)
    assert bi.build_identity()["commit"] == "a" * 40


def test_non_sha_values_are_never_echoed(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("GIT_COMMIT", "postgres://user:hunter2@db.internal/x")
    ident = bi.build_identity()
    assert ident["commit"] == "unknown"
    assert "hunter2" not in str(ident)


def test_build_time_from_file_and_validated(monkeypatch, tmp_path):
    f = tmp_path / "BUILD_TIME"
    f.write_text("2026-12-06T09:00:00Z\n")
    monkeypatch.setattr(bi, "_BUILD_TIME_FILE", f)
    assert bi.build_identity()["build_time"] == "2026-12-06T09:00:00Z"
    f.write_text("not a time /app/secret")
    assert bi.build_identity()["build_time"] == "unknown"
    monkeypatch.setattr(bi, "_BUILD_TIME_FILE", tmp_path / "missing")
    monkeypatch.delenv("BUILD_TIMESTAMP", raising=False)
    assert bi.build_identity()["build_time"] == "unknown"


def test_core_status_follows_loaded_module(monkeypatch):
    from suspensionlab.physics import kinematics
    monkeypatch.setattr(kinematics, "_HAVE_CPP", False)
    assert bi.build_identity()["native_core_loaded"] is False
    monkeypatch.setattr(kinematics, "_HAVE_CPP", True)
    assert bi.build_identity()["native_core_loaded"] is True


@pytest.mark.asyncio
async def test_health_and_ready_expose_exactly_the_three_fields(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("GIT_COMMIT", SHA)
    monkeypatch.setenv("DATABASE_URL_CANARY", "postgres://canary-host")
    mock_redis = AsyncMock()
    mock_redis.ping.return_value = True
    with patch("suspensionlab.backend.core.redis_client.get_async_redis", return_value=mock_redis):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            for path in ("/health", "/ready"):
                r = await c.get(path)
                assert r.status_code == 200, path
                build = r.json()["build"]
                assert set(build) == {"commit", "build_time", "native_core_loaded"}
                assert build["commit"] == SHA
                assert "canary-host" not in r.text
