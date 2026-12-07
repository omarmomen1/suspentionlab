"""
tests/test_team_pass_entitlements.py
====================================
Team Pass (Dec 2026 pricing decision): $499 per seat per year, one seat minimum,
buyer-chosen seat count via the Gumroad multiseat license quantity.

Covers:
  1. Activation stores purchase["quantity"] as the seat cap; a one-seat purchase is
     accepted (the three-seat minimum was cancelled on Dec 7, 2026), and a purchase
     stating zero or fewer seats is refused before the key is redeemed.
  2. The seat cap is copied onto the team and invitations enforce it; removing a
     member frees a seat.
  3. Entitlement precedence is the HIGHEST of organisation / team / user plan, so
     a paying team member in a stale free organisation keeps the team's plan.
  4. plan_ends_at (end of paid period from a Gumroad cancellation) ends the plan
     when it passes, for the buyer and for the team's members.
  5. Refund / chargeback / Stripe cancellation cascade to teams the buyer owns.
  6. The cancellation webhook never trusts its own payload: dates come from
     re-verifying the license against Gumroad's API.
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from suspensionlab.backend.api.routes import gumroad_routes
from suspensionlab.backend.config import settings
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import (
    UserContext,
    _effective_user_plan,
    _plan_with_expiry,
    verify_api_key,
)
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password
from suspensionlab.shared.models import PlanTier


# ─────────────────────────── helpers ─────────────────────────────────────────

async def _mk_user(db, **kw):
    u = User(
        email=kw.pop("email", f"teampass_{uuid.uuid4().hex[:8]}@test.com"),
        password_hash=hash_password("TeamPassTest123!"),
        name=kw.pop("name", "Team Pass Tester"),
        **kw,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _mk_team(db, owner: User, **kw) -> Team:
    team = Team(
        id=uuid.uuid4(),
        name=kw.pop("name", "Test Racing"),
        slug=f"test-racing-{uuid.uuid4().hex[:8]}",
        owner_id=owner.id,
        plan=kw.pop("plan", PlanTier.ENTERPRISE.value),
        **kw,
    )
    db.add(team)
    owner.team_id = team.id
    owner.team_role = "Owner"
    await db.commit()
    await db.refresh(team)
    return team


def _gumroad_httpx_mock(payload: dict):
    """httpx mock whose AsyncClient.post always returns `payload` as JSON."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = payload
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_resp)
    mock_httpx = MagicMock()
    mock_httpx.AsyncClient.return_value = mock_client
    return mock_httpx


def _override_user(app_instance, user: User, plan: str = "FREE"):
    app_instance.dependency_overrides[verify_api_key] = lambda: UserContext(
        user_id=str(user.id), plan=plan, email=user.email, name=user.name or "",
    )


def _bearer(user: User) -> dict:
    token = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    return {"Authorization": f"Bearer {token}"}


# ─────────────────── 1. Activation: seat count and minimum ───────────────────

@pytest.mark.asyncio
async def test_team_pass_activation_stores_purchase_seat_count(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    payload = {
        "success": True,
        "uses": 1,
        "purchase": {
            "product_id": "prod_team_test",
            "quantity": 5,
            "is_multiseat_license": True,
            "refunded": False,
            "chargebacked": False,
        },
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "TEAMKEY-5-SEATS"},
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "ENTERPRISE"
    await db_session.refresh(user)
    assert user.plan == PlanTier.ENTERPRISE.value
    assert user.team_pass_seats == 5
    assert user.plan_ends_at is None
    app_instance.dependency_overrides.pop(verify_api_key, None)


@pytest.mark.asyncio
async def test_team_pass_activation_accepts_a_single_seat(client, db_session, app_instance, monkeypatch):
    """One seat is a valid Team Pass since the three-seat minimum was cancelled."""
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    payload = {
        "success": True,
        "uses": 1,
        "purchase": {
            "product_id": "prod_team_test",
            "quantity": 1,
            "is_multiseat_license": True,
            "refunded": False,
            "chargebacked": False,
        },
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "TEAMKEY-1-SEAT"},
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "ENTERPRISE"
    await db_session.refresh(user)
    assert user.plan == PlanTier.ENTERPRISE.value
    assert user.team_pass_seats == 1
    assert user.gumroad_license_key == "TEAMKEY-1-SEAT"
    app_instance.dependency_overrides.pop(verify_api_key, None)


@pytest.mark.asyncio
@pytest.mark.parametrize("quantity", [0, -1])
async def test_team_pass_activation_refuses_a_non_positive_seat_count(client, db_session, app_instance, monkeypatch, quantity):
    """Zero or negative seats is not a seat: refused, and the key is not redeemed."""
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    payload = {
        "success": True,
        "uses": 1,
        "purchase": {
            "product_id": "prod_team_test",
            "quantity": quantity,
            "is_multiseat_license": True,
            "refunded": False,
            "chargebacked": False,
        },
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": f"TEAMKEY-{quantity}-SEATS"},
        )
    assert resp.status_code == 400, resp.text
    detail = resp.json()["detail"]
    assert "not redeemed" in detail.lower()
    assert "enterprise@suspensionlab.pro" in detail
    await db_session.refresh(user)
    assert user.plan == "FREE"
    assert user.gumroad_license_key is None
    assert user.team_pass_seats is None
    app_instance.dependency_overrides.pop(verify_api_key, None)


@pytest.mark.asyncio
async def test_pro_activation_carries_no_seat_cap(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    payload = {
        "success": True,
        "uses": 1,
        "purchase": {"product_id": "prod_pro_test", "quantity": 1, "refunded": False, "chargebacked": False},
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "PROKEY-1"},
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    await db_session.refresh(user)
    assert user.team_pass_seats is None
    app_instance.dependency_overrides.pop(verify_api_key, None)


# ─────────────────── 2. Team seat cap enforcement ────────────────────────────

@pytest.mark.asyncio
async def test_team_creation_copies_seat_cap_and_invitations_enforce_it(client, db_session):
    owner = await _mk_user(db_session, plan=PlanTier.ENTERPRISE.value, team_pass_seats=3)
    members = [await _mk_user(db_session, plan="FREE") for _ in range(3)]

    r = await client.post("/api/v1/teams/", json={"name": "Seat Cap Racing"}, headers=_bearer(owner))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["seat_count"] == 3
    team_id = body["id"]

    # Two invites fill the pass (owner + 2 = 3 seats).
    for m in members[:2]:
        r = await client.post(
            f"/api/v1/teams/{team_id}/invitations",
            json={"email": m.email, "role": "Engineer"},
            headers=_bearer(owner),
        )
        assert r.status_code == 200, r.text

    # The fourth member exceeds the cap.
    r = await client.post(
        f"/api/v1/teams/{team_id}/invitations",
        json={"email": members[2].email, "role": "Viewer"},
        headers=_bearer(owner),
    )
    assert r.status_code == 403
    assert "3 seats" in r.json()["detail"]

    # Removing a member frees the seat.
    r = await client.delete(
        f"/api/v1/teams/{team_id}/members/{members[0].id}",
        headers=_bearer(owner),
    )
    assert r.status_code == 200, r.text
    r = await client.post(
        f"/api/v1/teams/{team_id}/invitations",
        json={"email": members[2].email, "role": "Viewer"},
        headers=_bearer(owner),
    )
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_team_without_seat_cap_stays_unlimited(client, db_session):
    owner = await _mk_user(db_session, plan=PlanTier.ENTERPRISE.value)  # SLPRO / legacy: no cap
    r = await client.post("/api/v1/teams/", json={"name": "Uncapped Racing"}, headers=_bearer(owner))
    assert r.status_code == 201, r.text
    assert r.json()["seat_count"] is None
    team_id = r.json()["id"]

    for _ in range(12):  # well past the old "10 seats" copy
        m = await _mk_user(db_session, plan="FREE")
        r = await client.post(
            f"/api/v1/teams/{team_id}/invitations",
            json={"email": m.email, "role": "Viewer"},
            headers=_bearer(owner),
        )
        assert r.status_code == 200, r.text


# ─────────────────── 3. Entitlement precedence ───────────────────────────────

@pytest.mark.asyncio
async def test_paying_team_member_in_stale_free_org_keeps_team_plan(client, db_session):
    """The reported bug: organisation plan used to win outright, so a member of a
    paying team sitting in a stale free organisation lost ENTERPRISE."""
    org = Organization(
        id=uuid.uuid4(), name="Stale Org", slug=f"stale-{uuid.uuid4().hex[:8]}",
        plan=PlanTier.FREE.value,
    )
    db_session.add(org)
    owner = await _mk_user(db_session, plan=PlanTier.ENTERPRISE.value)
    team = await _mk_team(db_session, owner)

    member = await _mk_user(db_session, plan=PlanTier.FREE.value, organization_id=org.id)
    member.team_id = team.id
    member.team_role = "Engineer"
    await db_session.commit()

    resp = await client.get("/api/v1/users/me", headers=_bearer(member))
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == PlanTier.ENTERPRISE.value


@pytest.mark.asyncio
async def test_expired_team_plan_no_longer_grants_access(client, db_session):
    owner = await _mk_user(db_session, plan=PlanTier.ENTERPRISE.value)
    team = await _mk_team(
        db_session, owner, plan_ends_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    member = await _mk_user(db_session, plan=PlanTier.FREE.value)
    member.team_id = team.id
    member.team_role = "Engineer"
    await db_session.commit()

    resp = await client.get("/api/v1/users/me", headers=_bearer(member))
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == PlanTier.FREE.value


@pytest.mark.asyncio
async def test_expired_user_plan_no_longer_grants_access(client, db_session):
    user = await _mk_user(
        db_session,
        plan=PlanTier.ENTERPRISE.value,
        plan_ends_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    resp = await client.get("/api/v1/users/me", headers=_bearer(user))
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == PlanTier.FREE.value


def test_plan_with_expiry_helper():
    future = datetime.now(timezone.utc) + timedelta(days=100)
    past = datetime.now(timezone.utc) - timedelta(days=1)
    naive_past = (datetime.now(timezone.utc) - timedelta(days=1)).replace(tzinfo=None)
    assert _plan_with_expiry("ENTERPRISE", None) == "ENTERPRISE"
    assert _plan_with_expiry("ENTERPRISE", future) == "ENTERPRISE"
    assert _plan_with_expiry("ENTERPRISE", past) == "FREE"
    assert _plan_with_expiry("ENTERPRISE", naive_past) == "FREE"
    assert _plan_with_expiry("FREE", past) == "FREE"


# ─────────────────── 4/5. Refund and Stripe cascade to owned teams ───────────

@pytest.mark.asyncio
async def test_gumroad_refund_ends_owned_team_plan(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_seller_id", "seller_abc")
    owner = await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="gumroad",
        gumroad_license_key="GUMROAD-TEAM-REFUND",
    )
    team = await _mk_team(db_session, owner)
    member = await _mk_user(db_session, plan=PlanTier.FREE.value)
    member.team_id = team.id
    member.team_role = "Viewer"
    await db_session.commit()

    resp = await client.post("/api/v1/billing/gumroad/ping", data={
        "seller_id": "seller_abc",
        "license_key": "GUMROAD-TEAM-REFUND",
        "refunded": "true",
    })
    assert resp.status_code == 200
    await db_session.refresh(owner)
    await db_session.refresh(team)
    assert owner.plan == PlanTier.FREE.value
    assert team.plan == PlanTier.FREE.value


@pytest.mark.asyncio
async def test_stripe_subscription_deleted_ends_owned_team_plan(client, db_session, monkeypatch):
    import os
    os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test"
    owner = await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="stripe",
        billing_customer_id=f"cus_{uuid.uuid4().hex[:8]}",
    )
    team = await _mk_team(db_session, owner)

    event = {
        "id": f"evt_del_{uuid.uuid4().hex[:8]}",
        "type": "customer.subscription.deleted",
        "created": 1700000300,
        "data": {"object": {"customer": owner.billing_customer_id, "id": "sub_del_1"}},
    }
    with patch("stripe.Webhook.construct_event", return_value=event):
        resp = await client.post(
            "/api/v1/billing/webhooks/stripe",
            json=event,
            headers={"stripe-signature": "sig"},
        )
    assert resp.status_code == 200, resp.text
    await db_session.refresh(owner)
    await db_session.refresh(team)
    assert owner.plan == PlanTier.FREE.value
    assert team.plan == PlanTier.FREE.value


# ─────────────────── 6. Cancellation: end of paid period ─────────────────────

@pytest.mark.asyncio
async def test_cancellation_ping_records_end_of_paid_period_from_gumroad(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    owner = await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="gumroad",
        gumroad_license_key="GUMROAD-TEAM-CANCEL",
    )
    team = await _mk_team(db_session, owner)

    period_end = datetime.now(timezone.utc) + timedelta(days=180)
    payload = {
        "success": True,
        "purchase": {
            "product_id": "prod_team_test",
            "subscription_cancelled_at": period_end.isoformat(),
            "subscription_ended_at": None,
        },
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post("/api/v1/billing/gumroad/ping", data={
            "resource_name": "cancellation",
            "license_key": "GUMROAD-TEAM-CANCEL",
            "product_id": "prod_team_test",
            "cancelled_at": "1999-01-01T00:00:00Z",  # attacker-controlled body date, must be ignored
        })
    assert resp.status_code == 200
    await db_session.refresh(owner)
    await db_session.refresh(team)
    # The end date comes from Gumroad's API response, never from the ping body.
    assert owner.plan_ends_at is not None
    stored_end = owner.plan_ends_at
    if stored_end.tzinfo is None:  # SQLite returns naive datetimes
        stored_end = stored_end.replace(tzinfo=timezone.utc)
    assert abs((stored_end - period_end).total_seconds()) < 2
    assert team.plan_ends_at is not None
    # Access runs until the paid period ends: the plan itself is untouched for now.
    assert owner.plan == PlanTier.ENTERPRISE.value
    assert team.plan == PlanTier.ENTERPRISE.value
    assert _effective_user_plan(owner) == PlanTier.ENTERPRISE.value


@pytest.mark.asyncio
async def test_cancellation_ping_ignored_when_gumroad_shows_no_cancellation(client, db_session, monkeypatch):
    """A forged or stale cancellation ping changes nothing unless Gumroad's own
    API confirms the subscription is cancelled."""
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    owner = await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="gumroad",
        gumroad_license_key="GUMROAD-TEAM-FORGE",
    )

    payload = {
        "success": True,
        "purchase": {
            "product_id": "prod_team_test",
            "subscription_cancelled_at": None,
            "subscription_ended_at": None,
        },
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post("/api/v1/billing/gumroad/ping", data={
            "resource_name": "cancellation",
            "license_key": "GUMROAD-TEAM-FORGE",
            "product_id": "prod_team_test",
            "cancelled_at": "2030-01-01T00:00:00Z",
        })
    assert resp.status_code == 200
    await db_session.refresh(owner)
    assert owner.plan_ends_at is None
    assert owner.plan == PlanTier.ENTERPRISE.value


@pytest.mark.asyncio
async def test_cancellation_ping_rejects_unconfigured_product(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="gumroad",
        gumroad_license_key="GUMROAD-TEAM-BADPROD",
    )
    resp = await client.post("/api/v1/billing/gumroad/ping", data={
        "resource_name": "cancellation",
        "license_key": "GUMROAD-TEAM-BADPROD",
        "product_id": "some_other_product",
    })
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_new_activation_clears_previous_plan_end(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    owner = await _mk_user(
        db_session, plan=PlanTier.FREE.value,
        plan_ends_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    team = await _mk_team(db_session, owner, plan=PlanTier.FREE.value)
    team.plan_ends_at = datetime.now(timezone.utc) + timedelta(days=30)
    await db_session.commit()
    _override_user(app_instance, owner)

    payload = {
        "success": True,
        "uses": 1,
        "purchase": {
            "product_id": "prod_team_test",
            "quantity": 4,
            "refunded": False,
            "chargebacked": False,
        },
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": "TEAMKEY-RENEWED"},
        )
    assert resp.status_code == 200, resp.text
    await db_session.refresh(owner)
    await db_session.refresh(team)
    assert owner.plan_ends_at is None
    assert owner.team_pass_seats == 4
    assert team.plan == PlanTier.ENTERPRISE.value
    assert team.plan_ends_at is None
    assert team.seat_count == 4
    app_instance.dependency_overrides.pop(verify_api_key, None)


# ─── 7. /auth/me reports the plan the API actually authorises on ─────────────

@pytest.mark.asyncio
async def test_auth_me_reports_the_team_plan_a_member_actually_has(client, db_session):
    """/auth/me used to echo the raw user plan, so a paying team member's own
    account page said FREE while the API let them in."""
    owner = await _mk_user(db_session, plan=PlanTier.ENTERPRISE.value)
    team = await _mk_team(db_session, owner)
    member = await _mk_user(db_session, plan=PlanTier.FREE.value)
    member.team_id = team.id
    member.team_role = "Engineer"
    await db_session.commit()

    resp = await client.get("/api/v1/auth/me", headers=_bearer(member))
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == PlanTier.ENTERPRISE.value


@pytest.mark.asyncio
async def test_auth_me_reports_free_once_the_paid_period_has_ended(client, db_session):
    ended = datetime.now(timezone.utc) - timedelta(days=1)
    owner = await _mk_user(db_session, plan=PlanTier.ENTERPRISE.value, plan_ends_at=ended)
    await _mk_team(db_session, owner, plan_ends_at=ended)

    resp = await client.get("/api/v1/auth/me", headers=_bearer(owner))
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == PlanTier.FREE.value
