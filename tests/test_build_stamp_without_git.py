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


def test_the_image_stamp_wins_over_the_deploy_commit(monkeypatch, tmp_path):
    """The image records the commit it was built from; the platform records the deploy.

    A deploy that changes nothing the image copies leaves the image - and its stamp - as it
    was, so the platform commit is newer than the code. The identity published must be the
    build that happened, not a deploy commit printed beside an older build's time.
    """
    _no_commit_anywhere(monkeypatch)
    recorded = tmp_path / "BUILD_COMMIT"
    recorded.write_text("a98155e71b8fd0c14fda270d1b759c995da92f37\n", encoding="utf-8")
    monkeypatch.setenv("BUILD_COMMIT_FILE", str(recorded))
    monkeypatch.setenv("RENDER_GIT_COMMIT", "1f944e87594cf243c688f95595c567f84a8694e5")

    stamp = provenance.get_build_stamp()

    assert stamp["git_commit"] == "a98155e71b8fd0c14fda270d1b759c995da92f37"
    assert provenance.build_solver_version() == "build-a98155e71b8f"


def test_the_image_build_time_wins_over_a_deploy_timestamp(monkeypatch, tmp_path):
    """The commit and the time have to come from one build, so both come from the image."""
    _no_commit_anywhere(monkeypatch)
    (tmp_path / "BUILD_COMMIT").write_text("abc123def4567890", encoding="utf-8")
    (tmp_path / "BUILD_TIME").write_text("2026-12-07T06:13:09Z", encoding="utf-8")
    monkeypatch.setenv("BUILD_COMMIT_FILE", str(tmp_path / "BUILD_COMMIT"))
    monkeypatch.setenv("BUILD_TIME_FILE", str(tmp_path / "BUILD_TIME"))
    monkeypatch.setenv("BUILD_TIMESTAMP", "2026-12-07T06:47:00Z")

    assert provenance.get_build_stamp()["build_time"] == "2026-12-07T06:13:09Z"


def test_a_commit_file_that_is_not_a_sha_is_ignored(monkeypatch, tmp_path):
    _no_commit_anywhere(monkeypatch)
    recorded = tmp_path / "BUILD_COMMIT"
    recorded.write_text("/app/some/path\n", encoding="utf-8")
    monkeypatch.setenv("BUILD_COMMIT_FILE", str(recorded))
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123def4567890")

    assert provenance.get_build_stamp()["git_commit"] == "abc123def4567890"
