"""Fail-closed environment handling for demo account seeding.

An unset ENVIRONMENT used to be read as DEV in the seeding path, so a deployment that
forgot the variable would create james@company.com with a built-in password. These tests
pin the new behaviour: an unset environment is not development.
"""
import pytest

from suspensionlab.backend.database import seed


def _clear(monkeypatch, *names):
    for n in names:
        monkeypatch.delenv(n, raising=False)


def test_unset_environment_refuses_demo_seeding(monkeypatch):
    _clear(monkeypatch, "ENVIRONMENT", "ALLOW_DEMO_SEEDING")
    allowed, env, reason = seed.resolve_demo_seed_policy()
    assert allowed is False
    assert env == ""
    assert "ENVIRONMENT is not set" in reason


def test_unset_environment_with_explicit_opt_in_allows_seeding(monkeypatch):
    _clear(monkeypatch, "ENVIRONMENT")
    monkeypatch.setenv("ALLOW_DEMO_SEEDING", "true")
    allowed, env, _ = seed.resolve_demo_seed_policy()
    assert allowed is True
    assert env == "UNSET"


def test_explicit_dev_allows_seeding(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "DEV")
    _clear(monkeypatch, "ALLOW_DEMO_SEEDING")
    allowed, env, _ = seed.resolve_demo_seed_policy()
    assert (allowed, env) == (True, "DEV")


def test_explicit_disable_still_wins(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "DEV")
    monkeypatch.setenv("ALLOW_DEMO_SEEDING", "false")
    allowed, _, reason = seed.resolve_demo_seed_policy()
    assert allowed is False
    assert "ALLOW_DEMO_SEEDING is disabled" in reason


@pytest.mark.parametrize("env", ["PROD", "production", "TRIAL", "STAGING"])
def test_production_environments_raise(monkeypatch, env):
    monkeypatch.setenv("ENVIRONMENT", env)
    with pytest.raises(RuntimeError, match="non-development environment"):
        seed.resolve_demo_seed_policy()


def test_builtin_password_requires_an_explicit_dev_environment(monkeypatch):
    _clear(monkeypatch, "ENVIRONMENT", "DEMO_ADMIN_PASSWORD")
    with pytest.raises(RuntimeError, match="DEMO_ADMIN_PASSWORD"):
        seed.demo_password("DEMO_ADMIN_PASSWORD", "admin123!")

    monkeypatch.setenv("ENVIRONMENT", "DEV")
    assert seed.demo_password("DEMO_ADMIN_PASSWORD", "admin123!") == "admin123!"


def test_explicit_password_always_wins(monkeypatch):
    _clear(monkeypatch, "ENVIRONMENT")
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "from-the-environment")
    assert seed.demo_password("DEMO_ADMIN_PASSWORD", "admin123!") == "from-the-environment"


@pytest.mark.asyncio
async def test_seed_demo_users_does_not_touch_accounts_when_environment_is_unset(monkeypatch):
    _clear(monkeypatch, "ENVIRONMENT", "ALLOW_DEMO_SEEDING")

    class _RefusingEngine:
        def begin(self):
            raise RuntimeError("no database in this test")

    monkeypatch.setattr(seed, "engine", _RefusingEngine())
    monkeypatch.setattr(seed, "SessionLocal", lambda: (_ for _ in ()).throw(AssertionError("seeding reached the database")))

    await seed.seed_demo_users()  # returns quietly; never opens a session
