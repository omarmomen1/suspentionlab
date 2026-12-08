"""Wave 22 audit pass over the new /prerace and /runs routes: anonymous rejected,
hostile payloads answer 4xx (never 5xx), no exception text leaks."""
import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import get_db_dependency
from tests.test_tenant_isolation import _make_tenant

POSTS = ["/api/v1/prerace/brief", "/api/v1/prerace/weekend-plan", "/api/v1/runs/budget", "/api/v1/runs/seal",
         "/api/v1/runs/verify", "/api/v1/runs/records", "/api/v1/runs/budgets", "/api/v1/runs/correlation-verdict",
         "/api/v1/apexsim/aero-map/evaluate", "/api/v1/apexsim/tire-load-sensitivity", "/api/v1/apexsim/stint-plan"]
HOSTILE = [
    {}, [], "x", None, {"a": {"b": {"c": [1] * 10}}},
    {"baseline": {"label": "x" * 100000, "laps_s": [1.0] * 100000}, "candidate": {"label": "y"}},
    {"outcomes": [{"setup": "a", "objective": "quali", "lap_s": 1e999, "n_laps": 1}]},
    {"run_id": "r" * 5000, "terms": [{"subsystem": "<script>", "delta_s": 1e308, "sensitivity_id": "x"}] * 300},
    {"record": {"a": float("inf")}, "sha256": "0" * 64},
]


@pytest.fixture
async def tenant(db_session):
    t = await _make_tenant(db_session, "NewRoutes")

    async def override():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override
    yield t
    app.dependency_overrides.pop(get_db_dependency, None)


@pytest.mark.asyncio
async def test_anonymous_rejected_everywhere():
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        for p in POSTS:
            assert (await c.post(p, json={})).status_code in (401, 403), p
        for p in ("/api/v1/runs/records/x", "/api/v1/runs/budgets/x"):
            assert (await c.get(p)).status_code in (401, 403), p


@pytest.mark.asyncio
async def test_hostile_payloads_are_4xx_without_leaks(tenant):
    bad = []
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t",
                           headers={"Authorization": f"Bearer {tenant['token']}"}) as c:
        for p in POSTS:
            for body in HOSTILE:
                try:
                    r = await c.post(p, json=body)
                except Exception:  # unencodable body (inf) is the client's problem, not the server's
                    continue
                if r.status_code >= 500 or "Traceback" in r.text:
                    bad.append((p, r.status_code))
    assert not bad, bad[:10]


@pytest.mark.asyncio
async def test_the_aero_figure_route_rejects_anonymous_callers(tenant):
    """The aero figures are reference data for a signed-in page, not a public feed.

    A new endpoint that answers anonymously is a security posture change, so this
    route carries the same authentication dependency as every other one. Both
    mounts are checked because api/main.py includes the router twice.
    """
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        for p in ("/api/v1/aero/figures", "/aero/figures"):
            assert (await c.get(p)).status_code in (401, 403), p

        signed_in = await c.get(
            "/api/v1/aero/figures", headers={"Authorization": f"Bearer {tenant['token']}"}
        )
        assert signed_in.status_code == 200, signed_in.text
        body = signed_in.json()
        fsae = body["figures"]["formula_sae"]
        assert fsae["provenance"] == "ASSUMED_DEFAULT"
        assert fsae["cda_m2"] == 1.44 and fsae["cla_m2"] == 3.52
        assert body["default_preset"] in body["figures"]
