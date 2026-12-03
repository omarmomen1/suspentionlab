"""
tests/test_gumroad_product_mapping.py
=====================================
Gumroad cannot convert a one-time product into a membership product, so a store
switch to membership products means new product ids. Both id settings accept a
comma-separated list, so the old and the new product are valid at the same time:

  1. A key sold on the old product still activates, with the old id configured.
  2. A key sold on the new product activates when both ids are listed.
  3. A product id outside the list is refused, with the refused id named, and
     nothing is granted or downgraded.
  4. A cancellation notification carrying an old product id is still accepted
     and the end date still comes from Gumroad's own API.
  5. The Team Pass id list maps to ENTERPRISE from the purchase's product, not
     from the position of the id in the list.
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from suspensionlab.backend.api.routes import gumroad_routes
from suspensionlab.backend.config import settings
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.backend.security.jwt_utils import hash_password
from suspensionlab.shared.models import PlanTier


# ─────────────────────────── helpers ─────────────────────────────────────────

async def _mk_user(db, **kw):
    u = User(
        email=kw.pop("email", f"gumroadmap_{uuid.uuid4().hex[:8]}@test.com"),
        password_hash=hash_password("GumroadMapTest123!"),
        name=kw.pop("name", "Gumroad Mapping Tester"),
        **kw,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def _gumroad_httpx_mock(*payloads: dict):
    """httpx mock returning the given payloads in order (one per verify call)."""
    responses = []
    for payload in payloads:
        resp = MagicMock()
        resp.json.return_value = payload
        responses.append(resp)
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.post = AsyncMock(side_effect=responses)
    httpx_mock = MagicMock()
    httpx_mock.AsyncClient.return_value = client
    return httpx_mock, client


def _override_user(app_instance, user: User, plan: str = "FREE"):
    app_instance.dependency_overrides[verify_api_key] = lambda: UserContext(
        user_id=str(user.id), plan=plan, email=user.email, name=user.name or "",
    )


def _pro_purchase(product_id: str) -> dict:
    return {
        "success": True,
        "uses": 1,
        "purchase": {"product_id": product_id, "refunded": False, "chargebacked": False},
    }


# ─────────────────── 1. the old id keeps working on its own ──────────────────

@pytest.mark.asyncio
async def test_old_product_id_still_maps_to_pro(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old")
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    httpx_mock, http_client = _gumroad_httpx_mock(_pro_purchase("prod_pro_old"))
    with patch.object(gumroad_routes, "httpx", httpx_mock):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "OLD-PRODUCT-KEY-1"},
        )

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    assert http_client.post.call_args.kwargs["data"] == {
        "product_id": "prod_pro_old",
        "license_key": "OLD-PRODUCT-KEY-1",
        "increment_uses_count": "false",
    }
    await db_session.refresh(user)
    assert user.plan == PlanTier.PRO.value
    app_instance.dependency_overrides.pop(verify_api_key, None)


# ─────────────── 2. a second id in the list also maps to PRO ─────────────────

@pytest.mark.asyncio
async def test_second_product_id_in_list_maps_to_pro(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old, prod_pro_new")
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    # Gumroad refuses the old id for a key sold on the new product, then accepts
    # the new one. The whitespace after the comma must not survive into the call.
    httpx_mock, http_client = _gumroad_httpx_mock(
        {"success": False, "message": "That license does not exist for the provided product."},
        _pro_purchase("prod_pro_new"),
    )
    with patch.object(gumroad_routes, "httpx", httpx_mock):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "NEW-PRODUCT-KEY-2"},
        )

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    tried = [c.kwargs["data"]["product_id"] for c in http_client.post.call_args_list]
    assert tried == ["prod_pro_old", "prod_pro_new"]
    await db_session.refresh(user)
    assert user.plan == PlanTier.PRO.value
    app_instance.dependency_overrides.pop(verify_api_key, None)


# ─────── 3. an id outside the list is refused and named, nothing changes ─────

@pytest.mark.asyncio
async def test_unlisted_product_id_is_refused_with_the_id_named(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old,prod_pro_new")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_old")
    owner = await _mk_user(
        db_session, plan=PlanTier.PRO.value, plan_source="gumroad",
        gumroad_license_key="SOME-OTHER-PRODUCT-KEY",
    )

    # No httpx mock: the product id is refused before any Gumroad call is made.
    resp = await client.post("/api/v1/billing/gumroad/ping", data={
        "resource_name": "cancellation",
        "license_key": "SOME-OTHER-PRODUCT-KEY",
        "product_id": "prod_unrelated_999",
    })

    assert resp.status_code == 403, resp.text
    detail = resp.json()["detail"]
    assert "prod_unrelated_999" in detail
    assert "prod_pro_old" in detail and "prod_team_old" in detail
    await db_session.refresh(owner)
    assert owner.plan == PlanTier.PRO.value
    assert owner.plan_ends_at is None


# ──────── 4. a cancellation ping carrying an old id is still accepted ────────

@pytest.mark.asyncio
async def test_cancellation_ping_with_old_product_id_is_accepted(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old,prod_pro_new")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_old,prod_team_new")
    owner = await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="gumroad",
        gumroad_license_key="OLD-TEAM-KEY-CANCEL",
    )

    period_end = datetime.now(timezone.utc) + timedelta(days=90)
    payload = {
        "success": True,
        "purchase": {
            "product_id": "prod_team_old",
            "subscription_cancelled_at": period_end.isoformat(),
            "subscription_ended_at": None,
        },
    }
    httpx_mock, http_client = _gumroad_httpx_mock(payload)
    with patch.object(gumroad_routes, "httpx", httpx_mock):
        resp = await client.post("/api/v1/billing/gumroad/ping", data={
            "resource_name": "cancellation",
            "license_key": "OLD-TEAM-KEY-CANCEL",
            "product_id": "prod_team_old",
            "cancelled_at": "1999-01-01T00:00:00Z",  # body date must be ignored
        })

    assert resp.status_code == 200, resp.text
    assert http_client.post.call_args.kwargs["data"]["product_id"] == "prod_team_old"
    await db_session.refresh(owner)
    assert owner.plan_ends_at is not None
    stored_end = owner.plan_ends_at
    if stored_end.tzinfo is None:  # SQLite returns naive datetimes
        stored_end = stored_end.replace(tzinfo=timezone.utc)
    assert abs((stored_end - period_end).total_seconds()) < 2
    # The paid period runs to its end: the plan itself is untouched for now.
    assert owner.plan == PlanTier.ENTERPRISE.value


# ─── 5. the plan comes from the purchase's product, not the list position ────

@pytest.mark.asyncio
async def test_team_id_in_list_maps_to_enterprise_regardless_of_order(
    client, db_session, app_instance, monkeypatch
):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_new")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_new,prod_team_old")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    # Pro id refused, the first team id refused, the second team id accepts.
    httpx_mock, http_client = _gumroad_httpx_mock(
        {"success": False},
        {"success": False},
        {
            "success": True,
            "uses": 1,
            "purchase": {
                "product_id": "prod_team_old",
                "quantity": 4,
                "is_multiseat_license": True,
                "refunded": False,
                "chargebacked": False,
            },
        },
    )
    with patch.object(gumroad_routes, "httpx", httpx_mock):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "OLD-TEAM-KEY-ACTIVATE"},
        )

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "ENTERPRISE"
    tried = [c.kwargs["data"]["product_id"] for c in http_client.post.call_args_list]
    assert tried == ["prod_pro_new", "prod_team_new", "prod_team_old"]
    await db_session.refresh(user)
    assert user.plan == PlanTier.ENTERPRISE.value
    assert user.team_pass_seats == 4
    app_instance.dependency_overrides.pop(verify_api_key, None)
