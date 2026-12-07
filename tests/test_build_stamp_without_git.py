"""A build that cannot name its commit must still name itself.

The deployed API image has no .git and no commit environment variable, so the stamp fell back
to the literal "nogit" and every result on /quarter-car read "build-nogit" - a build id that
identifies no build. The image does write /app/BUILD_TIME, and the platform env may carry the
commit under another name.
"""
from __future__ import annotations

import pytest

from suspensionlab.physics import provenance

_COMMIT_ENVS = (
    "GIT_COMMIT",
    "RENDER_GIT_COMMIT",
    "VERCEL_GIT_COMMIT_SHA",
    "SOURCE_COMMIT",
    "COMMIT_SHA",
    "GITHUB_SHA",
)
_TIME_ENVS = ("BUILD_TIMESTAMP", "VERCEL_DEPLOYMENT_CREATED_AT")


@pytest.fixture(autouse=True)
def _clear_stamp_cache():
    provenance.get_build_stamp.cache_clear()
    yield
    provenance.get_build_stamp.cache_clear()


def _no_commit_anywhere(monkeypatch):
    for name in _COMMIT_ENVS + _TIME_ENVS:
        monkeypatch.delenv(name, raising=False)
    # A checkout with no git binary answering, which is the container's situation.
    monkeypatch.setattr(
        provenance.subprocess, "run", lambda *a, **k: type("Done", (), {"stdout": ""})()
    )


def test_a_build_with_no_commit_stamps_its_image_build_time(monkeypatch, tmp_path):
    _no_commit_anywhere(monkeypatch)
    stamp_file = tmp_path / "BUILD_TIME"
    stamp_file.write_text("2026-12-07T06:12:00Z", encoding="utf-8")
    monkeypatch.setenv("BUILD_TIME_FILE", str(stamp_file))

    version = provenance.build_solver_version()

    assert "nogit" not in version
    assert "2026-12-07T06:12Z" in version


def test_the_platform_commit_variable_is_used(monkeypatch):
    _no_commit_anywhere(monkeypatch)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123def4567890")

    assert provenance.build_solver_version() == "build-abc123def456"


def test_a_base_version_keeps_the_commit_suffix(monkeypatch):
    _no_commit_anywhere(monkeypatch)
    monkeypatch.setenv("GIT_COMMIT", "fedcba9876543210")

    assert provenance.build_solver_version("2.4.0-BDF") == "2.4.0-BDF+fedcba987654"


def test_a_build_with_nothing_to_prove_says_unknown_not_nogit(monkeypatch):
    _no_commit_anywhere(monkeypatch)
    monkeypatch.setenv("BUILD_TIME_FILE", "/nonexistent/BUILD_TIME")

    version = provenance.build_solver_version()

    assert "nogit" not in version
    assert version.startswith("build-")
