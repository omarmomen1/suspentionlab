"""Signup provisions the one real trial (7 days, 50 runs) and is all-or-nothing."""
import pytest
from httpx import AsyncClient
from sqlalchemy import select, func

from suspensionlab.backend.services.trial_service import DEFAULT_SIMULATION_LIMIT

PW = "Password123!"


@pytest.mark.asyncio
async def test_new_signup_gets_real_trial(client: AsyncClient):
    r = await client.post("/api/v1/auth/register", json={"email": "fresh1@test.com", "password": PW, "name": "Fresh"})
    assert r.status_code == 201, r.json()
    d = r.json()
    assert d["plan"] == "TRIAL" and d["is_trial"] is True
    assert d["trial_status"] == "ACTIVE" and d["trial_expires_at"]
    assert d["redirect_url"] == "/evaluation"
    h = {"Authorization": f"Bearer {d['token']}"}
    st = await client.get("/api/v1/trials/status", headers=h)
    assert st.status_code == 200, st.text
    t = st.json()
    # The limit is the product's own constant, not a number this test chooses: a trial
    # gets DEFAULT_SIMULATION_LIMIT runs because that is what the trial is.
    assert t["simulation_run_limit"] == DEFAULT_SIMULATION_LIMIT
    assert t["simulation_run_count"] == 0
    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    assert me["is_trial"] is True and me["trial_status"] == "ACTIVE"


@pytest.mark.asyncio
async def test_duplicate_signup_still_generic_409(client: AsyncClient):
    body = {"email": "dupe2@test.com", "password": PW}
    assert (await client.post("/api/v1/auth/register", json=body)).status_code == 201
    r = await client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 409
    assert r.json()["detail"].startswith("Registration could not be completed")


@pytest.mark.asyncio
async def test_failure_mid_provisioning_leaves_nothing_and_retry_works(client: AsyncClient, monkeypatch):
    from suspensionlab.backend.services import trial_service as ts
    from suspensionlab.backend.database.core import get_db_dependency  # noqa
    # The seeded evaluation KPIs are memoised per process (#400), and provisioning
    # calls the memoised wrapper, not the solver directly. Injecting the failure at
    # the solver would only fire on a cold memo, so this test would pass alone and
    # fail whenever an earlier test had already seeded a trial. The wrapper is the
    # call provisioning actually makes, so it is the honest place to fail it.
    real = ts.seeded_evaluation_kpis
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("solver exploded mid-provisioning")

    monkeypatch.setattr(ts, "seeded_evaluation_kpis", boom)
    body = {"email": "halfway@test.com", "password": PW}
    try:
        r = await client.post("/api/v1/auth/register", json=body)
        assert r.status_code >= 500
    except RuntimeError:
        pass
    assert calls["n"] >= 1
    monkeypatch.setattr(ts, "seeded_evaluation_kpis", real)
    # Nothing half-made: the same email can sign up and gets the trial.
    r2 = await client.post("/api/v1/auth/register", json=body)
    assert r2.status_code == 201, r2.text
    assert r2.json()["is_trial"] is True
    st = await client.get("/api/v1/trials/status", headers={"Authorization": f"Bearer {r2.json()['token']}"})
    assert st.status_code == 200
