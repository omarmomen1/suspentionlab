"""The inline guard asks the solver registry before it bills a run.

solver_gate.FREE_SOLVER_ROUTES is the list of endpoints that run no solver, each with a written
reason. The inline guard caps concurrent inline solves and meters one monthly run per entry,
and it never consulted that list, so every route on a guarded router was charged a run: the
validity card the quarter-car page fetches after a solve, the kinematics page's /info call on
mount, the durability reads. These tests pin the guard to the registry: an endpoint the
registry declares free bills nothing, an endpoint added to the registry tomorrow is free
without touching the guard, and an endpoint that does run a solver is still billed.
"""
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from suspensionlab.backend.api.main import app
from suspensionlab.backend.api.routes import solver_gate
from suspensionlab.backend.core import compute_governance, redis_client
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token

USER = type("U", (), {"user_id": str(uuid.uuid4()), "plan": "PRO"})()


def _handler(name: str):
    def endpoint():  # pragma: no cover - never called, only named
        return None

    endpoint.__name__ = name
    return endpoint


def _request(handler_name: str | None) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/probe",
        "headers": [],
        "query_string": b"",
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 1234),
    }
    if handler_name is not None:
        scope["endpoint"] = _handler(handler_name)
    return Request(scope)


def _counting_meter(monkeypatch):
    charges = {"n": 0}

    async def counting_meter(*args, **kwargs):
        charges["n"] += 1

    # Production runs with Redis disabled, which is the path where the guard bills a run.
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    monkeypatch.setattr(compute_governance, "meter_simulation", counting_meter)
    return charges


async def _runs_billed(monkeypatch, handler_name: str | None) -> int:
    charges = _counting_meter(monkeypatch)
    guard = compute_governance.inline_compute_guard(request=_request(handler_name), user=USER)
    await guard.__anext__()
    await guard.aclose()
    return charges["n"]


@pytest.mark.asyncio
@pytest.mark.parametrize("handler_name", sorted(solver_gate.FREE_SOLVER_ROUTES))
async def test_a_solver_free_endpoint_bills_nothing(monkeypatch, handler_name):
    assert await _runs_billed(monkeypatch, handler_name) == 0, (
        f"{handler_name} is declared solver-free in FREE_SOLVER_ROUTES "
        f"({solver_gate.FREE_SOLVER_ROUTES[handler_name]}) but the guard billed a run for it"
    )


@pytest.mark.asyncio
async def test_the_guard_follows_the_registry_rather_than_a_list_of_its_own(monkeypatch):
    monkeypatch.setitem(
        solver_gate.FREE_SOLVER_ROUTES, "brand_new_read", "pinned by this test; no solver runs"
    )
    assert await _runs_billed(monkeypatch, "brand_new_read") == 0, (
        "an endpoint added to FREE_SOLVER_ROUTES still billed a run; the guard is reading its "
        "own list, not the registry"
    )


@pytest.mark.asyncio
async def test_an_endpoint_that_runs_a_solver_is_still_billed(monkeypatch):
    assert await _runs_billed(monkeypatch, "solve_quarter_car") == 1, (
        "the registry is an exception list, not a switch-off: an endpoint that does run a "
        "solver still costs one run"
    )


def test_the_validity_route_is_declared_solver_free_with_a_reason():
    reason = solver_gate.FREE_SOLVER_ROUTES.get("model_validity")
    assert reason, "POST /models/validity belongs in the registry, with its reason written down"
    assert "solver" in reason.lower()


@pytest.mark.asyncio
async def test_the_validity_card_costs_nothing_through_the_app(monkeypatch):
    charges = _counting_meter(monkeypatch)

    user_id = uuid.uuid4()
    email = f"registry-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
    org_id, team_id = uuid.uuid4(), uuid.uuid4()
    async with SessionLocal() as db:
        db.add(
            User(
                id=user_id,
                email=email,
                password_hash="test_pw_hash",
                organization_id=org_id,
                team_id=team_id,
                org_role="MEMBER",
                team_role="ENGINEER",
                plan="PRO",
            )
        )
        await db.commit()
    token = create_access_token(
        {
            "sub": str(user_id),
            "user_id": str(user_id),
            "email": email,
            "role": "ENGINEER",
            "plan": "PRO",
            "organization_id": str(org_id),
            "team_id": str(team_id),
        }
    )
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        card = await client.post(
            "/api/v1/models/validity",
            json={"model": "quarter_car", "params": {"m_s": 300.0, "k_s": 35000.0}},
            headers=headers,
        )
    assert card.status_code == 200, card.text
    assert charges["n"] == 0, "the validity card was billed a run through the app"
