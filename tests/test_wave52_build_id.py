"""Wave 52: build id comes from CI, or is UNSET. Never a fake release id."""
import importlib

import pytest

from suspensionlab.backend.services import build_id

_VARS = ("GIT_COMMIT", "VERCEL_GIT_COMMIT_SHA", "RENDER_GIT_COMMIT", "SOURCE_COMMIT", "COMMIT_SHA", "GITHUB_SHA")


def _clear(monkeypatch):
    for v in _VARS:
        monkeypatch.delenv(v, raising=False)


def test_unset_when_no_env(monkeypatch):
    _clear(monkeypatch)
    assert build_id.resolve_build_id() == "UNSET"


def test_git_commit_wins(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("GITHUB_SHA", "bbbb")
    monkeypatch.setenv("GIT_COMMIT", "aaaa1111")
    assert build_id.resolve_build_id() == "aaaa1111"


def test_render_git_commit_is_read(monkeypatch):
    """Production runs on Render, which sets RENDER_GIT_COMMIT and none of the others.

    Before this the chain did not include it, so every report written in production
    stored "UNSET" as its provenance - five characters where a 40-character commit
    belongs.
    """
    _clear(monkeypatch)
    sha = "dacc3983029a176ceff51148f00f36f4c931b468"
    monkeypatch.setenv("RENDER_GIT_COMMIT", sha)
    assert build_id.resolve_build_id() == sha


def test_git_commit_still_wins_over_render(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "render1111")
    monkeypatch.setenv("GIT_COMMIT", "aaaa1111")
    assert build_id.resolve_build_id() == "aaaa1111"


def test_blank_is_unset(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("GIT_COMMIT", "  ")
    assert build_id.resolve_build_id() == "UNSET"


def test_report_service_has_no_fake_default(monkeypatch):
    _clear(monkeypatch)
    import suspensionlab.backend.services.report_service as rs
    rs = importlib.reload(rs)
    assert rs.SOFTWARE_BUILD == "UNSET"
    assert "BUILD-REL" not in rs.SOFTWARE_BUILD


def test_no_fake_build_string_left_in_product_code():
    import pathlib
    root = pathlib.Path(build_id.__file__).resolve().parents[2]
    hits = [str(p) for p in root.rglob("*.py") if "BUILD-REL-2026" in p.read_text(encoding="utf-8", errors="ignore")
            and p.name != "build_id.py"]
    assert hits == []


def test_backend_images_and_ci_pass_the_commit():
    import pathlib
    root = pathlib.Path(build_id.__file__).resolve().parents[4]
    for name in ("Dockerfile.backend", "Dockerfile"):
        text = (root / name).read_text(encoding="utf-8")
        assert 'ARG GIT_COMMIT=""' in text and "ENV GIT_COMMIT=${GIT_COMMIT}" in text, name
    ci = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "GIT_COMMIT=${{ github.sha }}" in ci
