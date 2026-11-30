"""Wave 12: authenticated sweep of every parametrised GET route with an id
that belongs to nobody. A foreign or unknown id must never answer 200 with
data, and must never crash into a 5xx (information leak / availability)."""
from __future__ import annotations

import re
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import get_db_dependency
from tests.test_tenant_isolation import _make_tenant

# Routes that legitimately answer 200 for any id or are not resource lookups.
ALLOW_200 = re.compile(r"(/health|/ready|/docs|/openapi|/redoc|/status|/pricing|/catalog|/schema|/templates|/presets)", re.I)
SKIP = re.compile(r"(/ws|websocket|/stream|/events|/sse|/download|/export)", re.I)


def _targets():
    out = []
    for path, ops in app.openapi()["paths"].items():
        if "get" in ops and "{" in path and not SKIP.search(path):
            out.append(path)
    return sorted(set(out))


@pytest.fixture
async def tenant(db_session):
    t = await _make_tenant(db_session, "Sweep")

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override_get_db
    yield t
    app.dependency_overrides.pop(get_db_dependency, None)


@pytest.mark.asyncio
async def test_unknown_ids_never_leak_or_crash(tenant):
    paths = _targets()
    assert len(paths) > 20, "route discovery found too few parametrised GET routes"
    bad = []
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
        headers={"Authorization": f"Bearer {tenant['token']}"},
    ) as client:
        for path in paths:
            url = re.sub(r"\{[^}]+\}", lambda m: str(uuid.uuid4()), path)
            res = await client.get(url)
            if res.status_code >= 500:
                bad.append((res.status_code, path))
            elif res.status_code == 200 and not ALLOW_200.search(path):
                body = res.json() if "json" in res.headers.get("content-type", "") else None
                empty = isinstance(body, dict) and (
                    body.get("total") == 0 or not any(isinstance(v, (list, dict)) and v for v in body.values())
                )
                if not empty:
                    bad.append((200, path))
    assert not bad, f"{len(bad)} routes misbehave for unknown ids: {bad[:25]}"


@pytest.mark.asyncio
async def test_scim_org_token_cannot_touch_another_orgs_user(db_session):
    """A per-organization SCIM token is confined to its own organization (PUT/PATCH/DELETE by id)."""
    import secrets
    from suspensionlab.backend.api.routes.scim_routes import SCIMAuthContext, _org_scoped_user_query, _org_scoped_group_query

    a = await _make_tenant(db_session, "ScimA")
    b = await _make_tenant(db_session, "ScimB")
    auth_a = SCIMAuthContext(organization_id=str(a["org_id"]), is_global=False)
    own = (await db_session.execute(_org_scoped_user_query(auth_a, a["user_id"]))).scalar_one_or_none()
    foreign = (await db_session.execute(_org_scoped_user_query(auth_a, b["user_id"]))).scalar_one_or_none()
    assert own is not None
    assert foreign is None
    unscoped = SCIMAuthContext(organization_id=None, is_global=False)
    assert (await db_session.execute(_org_scoped_user_query(unscoped, a["user_id"]))).scalar_one_or_none() is None
    global_auth = SCIMAuthContext(organization_id=None, is_global=True)
    assert (await db_session.execute(_org_scoped_user_query(global_auth, b["user_id"]))).scalar_one_or_none() is not None
    assert (await db_session.execute(_org_scoped_group_query(auth_a, __import__("uuid").uuid4()))).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_decision_lineage_unknown_or_foreign_id_is_404(db_session):
    a = await _make_tenant(db_session, "LinA")

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
            headers={"Authorization": f"Bearer {a['token']}"},
        ) as client:
            res = await client.get(f"/api/v1/decision-loop/reconstruct/{uuid.uuid4()}")
        assert res.status_code == 404, res.text[:200]
    finally:
        app.dependency_overrides.pop(get_db_dependency, None)
