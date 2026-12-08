"""
tests/test_gumroad_known_products.py
====================================
The plan must follow the purchase Gumroad actually verified, not a list of
product ids that has to be kept in sync with the store by hand.

On 2026-12-08 the live store and the deployed settings had drifted apart:

  * the Pro Engineer Pass on sale (id n7Fkrczdx5j7Q7qFeY2irQ==) was not in the
    configured list, so every Pro buyer's valid key was refused with a 400;
  * the ten-seat Race Team & FSAE pass (id mq3mROfA_H8Ivwux9gYzLg==) was in the
    Pro list, so a $499 buyer was granted PRO, one seat, and no team.

The tests below are the behaviour the fix has to hold:

  1. A Pro key activates Pro when the configured list does not mention the Pro
     product at all.
  2. A Team Pass key activates ENTERPRISE with the seats it bought, with no team
     list configured.
  3. The ten-seat legacy product grants ENTERPRISE with ten seats, not Pro with
     one.
  4. An unknown product is still refused, named, and changes no plan.
  5. An empty configuration still maps the known products.
  6. A product re-created in the store (new id, same permalink) still maps.
  7. A cancellation notification for a known product is accepted even when the
     configured list has drifted.
  8. The earlier $50 Pro listing, which still sells keys that tell the buyer to
     paste them to unlock Pro, grants Pro rather than being refused.

Product ids and permalinks in these tests are the live store's own values,
read from suspendlab.gumroad.com on 2026-12-08.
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

PRO_ID = "n7Fkrczdx5j7Q7qFeY2irQ=="
TEAM_PASS_ID = "kp5RZMFTS1F9vKa3wbEtVg=="
LEGACY_TEN_SEAT_ID = "mq3mROfA_H8Ivwux9gYzLg=="
EARLY_PRO_50_ID = "x-z05JyRsxJ_druSGL6fRQ=="

# The list the deployed API was actually holding on 2026-12-08.
DRIFTED_PRODUCTION_LIST = f"{LEGACY_TEN_SEAT_ID},{TEAM_PASS_ID}"

# What the store says the Race Team & FSAE pass is: a ten-seat product, read from
# suspendlab.gumroad.com on 2026-12-08 with the ids above. Named rather than written into the
# assertion, so the expected seat count carries where it came from.
LEGACY_TEN_SEAT_PRODUCT_SEATS = 10


# ─────────────────────────── helpers ─────────────────────────────────────────

async def _mk_user(db, **kw):
    u = User(
        email=kw.pop("email", f"gumroadknown_{uuid.uuid4().hex[:8]}@test.com"),
        password_hash=hash_password("GumroadKnownTest123!"),
        name=kw.pop("name", "Gumroad Known Product Tester"),
        **kw,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def _gumroad_router(*purchases: dict, answers: dict[str, dict] | None = None):
    """httpx mock that accepts a key only for the products given.

    Each purchase is keyed by the product id or permalink the request asked
    about, so a test does not depend on the order candidates are tried in. A
    product that is not in the map answers the way Gumroad does for a key that
    belongs to a different product. ``answers`` maps a product the request asks
    about to the purchase Gumroad returns for it, for the case where Gumroad
    accepts the key and names a different product in its response.
    """
    accepted: dict[str, dict] = {}
    for purchase in purchases:
        if purchase.get("product_id"):
            accepted[purchase["product_id"]] = purchase
        if purchase.get("permalink"):
            accepted[purchase["permalink"]] = purchase
    accepted.update(answers or {})

    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)

    async def _post(_url, data=None, timeout=None):
        data = data or {}
        key = data.get("product_id") or data.get("product_permalink")
        purchase = accepted.get(key)
        resp = MagicMock()
        if purchase is None:
            resp.json.return_value = {
                "success": False,
                "message": "That license does not exist for the provided product.",
            }
        else:
            resp.json.return_value = {"success": True, "uses": 1, "purchase": purchase}
        return resp

    client.post = AsyncMock(side_effect=_post)
    httpx_mock = MagicMock()
    httpx_mock.AsyncClient.return_value = client
    return httpx_mock, client


def _asked_about(client) -> list[str]:
    """Every product id or permalink the server asked Gumroad about, in order."""
    asked = []
    for call in client.post.call_args_list:
        data = call.kwargs.get("data") or {}
        asked.append(data.get("product_id") or data.get("product_permalink"))
    return asked


def _override_user(app_instance, user: User, plan: str = "FREE"):
    app_instance.dependency_overrides[verify_api_key] = lambda: UserContext(
        user_id=str(user.id), plan=plan, email=user.email, name=user.name or "",
    )


async def _activate(client, app_instance, user, license_key: str, httpx_mock, monkeypatch):
    _override_user(app_instance, user)
    with patch.object(gumroad_routes, "httpx", httpx_mock):
        try:
            resp = await client.post(
                "/api/v1/billing/verify-license",
                json={"license_key": license_key},
            )
        finally:
            app_instance.dependency_overrides.pop(verify_api_key, None)
    return resp


# ── 1. a Pro key works when the Pro product is missing from the list ─────────

@pytest.mark.asyncio
async def test_pro_key_activates_pro_when_the_pro_id_is_not_configured(
    client, db_session, app_instance, monkeypatch
):
    monkeypatch.setattr(settings, "gumroad_product_id", DRIFTED_PRODUCTION_LIST)
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    httpx_mock, http_client = _gumroad_router(
        {"product_id": PRO_ID, "refunded": False, "chargebacked": False}
    )
    resp = await _activate(client, app_instance, user, "PRO-KEY-FROM-UNLISTED-PRODUCT", httpx_mock, monkeypatch)

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    assert PRO_ID in _asked_about(http_client), "the Pro product was never asked about"
    await db_session.refresh(user)
    assert user.plan == PlanTier.PRO.value
    assert user.gumroad_license_key == "PRO-KEY-FROM-UNLISTED-PRODUCT"


# ── 2. a Team Pass key activates ENTERPRISE with the seats it bought ─────────

@pytest.mark.asyncio
async def test_team_pass_key_activates_enterprise_with_its_seats(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old")
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    httpx_mock, http_client = _gumroad_router(
        {
            "product_id": TEAM_PASS_ID,
            "quantity": 5,
            "is_multiseat_license": True,
            "refunded": False,
            "chargebacked": False,
        }
    )
    resp = await _activate(client, app_instance, user, "TEAM-PASS-KEY-FIVE-SEATS", httpx_mock, monkeypatch)

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "ENTERPRISE"
    assert TEAM_PASS_ID in _asked_about(http_client)
    await db_session.refresh(user)
    assert user.plan == PlanTier.ENTERPRISE.value
    assert user.team_pass_seats == 5


# ── 3. the ten-seat legacy product is ENTERPRISE with ten seats ──────────────

@pytest.mark.asyncio
async def test_legacy_ten_seat_product_grants_enterprise_with_ten_seats(client, db_session, app_instance, monkeypatch):
    # This is the deployed list exactly: the ten-seat product is the only Pro id.
    monkeypatch.setattr(settings, "gumroad_product_id", DRIFTED_PRODUCTION_LIST)
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    httpx_mock, _http_client = _gumroad_router(
        {
            "product_id": LEGACY_TEN_SEAT_ID,
            "quantity": 1,
            "is_multiseat_license": False,
            "refunded": False,
            "chargebacked": False,
        }
    )
    resp = await _activate(client, app_instance, user, "TEN-SEAT-KEY-LEGACY-PRODUCT", httpx_mock, monkeypatch)

    expected_seats = LEGACY_TEN_SEAT_PRODUCT_SEATS
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "ENTERPRISE"
    await db_session.refresh(user)
    assert user.plan == PlanTier.ENTERPRISE.value
    assert user.team_pass_seats == expected_seats


# ── 4. an unknown product is refused, named, and changes no plan ─────────────

@pytest.mark.asyncio
async def test_unknown_product_is_refused_and_changes_no_plan(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old")
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    # Gumroad accepts the key for the configured product but names a product
    # this server does not know, which must not be granted.
    httpx_mock, _http_client = _gumroad_router(
        answers={"prod_pro_old": {"product_id": "prod_unknown_999", "refunded": False, "chargebacked": False}}
    )
    resp = await _activate(client, app_instance, user, "SOMEONE-ELSES-PRODUCT-KEY", httpx_mock, monkeypatch)

    assert resp.status_code == 400, resp.text
    assert "prod_unknown_999" in resp.json()["detail"]
    await db_session.refresh(user)
    assert user.plan == PlanTier.FREE.value
    assert user.gumroad_license_key is None


# ── 5. an empty configuration still maps the known products ──────────────────

@pytest.mark.asyncio
async def test_empty_configuration_still_maps_the_team_pass(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", None)
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    httpx_mock, _http_client = _gumroad_router(
        {"product_id": TEAM_PASS_ID, "quantity": 2, "is_multiseat_license": True}
    )
    resp = await _activate(client, app_instance, user, "TEAM-PASS-KEY-NO-CONFIG", httpx_mock, monkeypatch)

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "ENTERPRISE"
    await db_session.refresh(user)
    assert user.team_pass_seats == 2


@pytest.mark.asyncio
async def test_empty_configuration_still_maps_the_pro_product(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", None)
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    httpx_mock, _http_client = _gumroad_router({"product_id": PRO_ID})
    resp = await _activate(client, app_instance, user, "PRO-KEY-NO-CONFIG", httpx_mock, monkeypatch)

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    await db_session.refresh(user)
    assert user.plan == PlanTier.PRO.value


# ── 6. a product re-created in the store still maps by permalink ─────────────

@pytest.mark.asyncio
async def test_recreated_product_maps_by_permalink(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_old")
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    # A new product with a new id, still sold at the Pro permalink: the key is
    # found through the permalink and maps to Pro.
    httpx_mock, http_client = _gumroad_router(
        {"product_id": "brand_new_pro_id==", "permalink": "suspensionlab-pro", "refunded": False}
    )
    resp = await _activate(client, app_instance, user, "RECREATED-PRO-KEY", httpx_mock, monkeypatch)

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    assert "suspensionlab-pro" in _asked_about(http_client)
    await db_session.refresh(user)
    assert user.plan == PlanTier.PRO.value


# ── 7. a cancellation for a known product is accepted when unconfigured ──────

@pytest.mark.asyncio
async def test_cancellation_for_known_product_is_accepted_when_not_configured(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(settings, "gumroad_product_id", None)
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    owner = await _mk_user(
        db_session, plan=PlanTier.ENTERPRISE.value, plan_source="gumroad",
        gumroad_license_key="TEAM-PASS-CANCELLED-KEY",
    )

    period_end = datetime.now(timezone.utc) + timedelta(days=30)
    httpx_mock, _http_client = _gumroad_router(
        {
            "product_id": TEAM_PASS_ID,
            "subscription_cancelled_at": period_end.isoformat(),
            "subscription_ended_at": None,
        }
    )
    with patch.object(gumroad_routes, "httpx", httpx_mock):
        resp = await client.post("/api/v1/billing/gumroad/ping", data={
            "resource_name": "cancellation",
            "license_key": "TEAM-PASS-CANCELLED-KEY",
            "product_id": TEAM_PASS_ID,
        })

    assert resp.status_code == 200, resp.text
    await db_session.refresh(owner)
    assert owner.plan_ends_at is not None
    stored_end = owner.plan_ends_at
    if stored_end.tzinfo is None:  # SQLite returns naive datetimes
        stored_end = stored_end.replace(tzinfo=timezone.utc)
    assert stored_end == period_end, "the paid period must end when the store said it ends"
    # The paid period runs to its end: the plan itself is untouched for now.
    assert owner.plan == PlanTier.ENTERPRISE.value

# ── 8. the earlier $50 Pro listing also grants Pro ───────────────────────────

@pytest.mark.asyncio
async def test_earlier_50_dollar_pro_listing_grants_pro(client, db_session, app_instance, monkeypatch):
    """The $50 "pro" product is a published Pro listing that issues keys.

    It sits alongside the $79 Pro Engineer Pass, so its price undercuts the newer
    one; that is a pricing question for the owner. What a buyer paid for is Pro,
    and the content the product delivers tells them to paste the key to unlock
    Pro, so Pro is what they get.
    """
    monkeypatch.setattr(settings, "gumroad_product_id", DRIFTED_PRODUCTION_LIST)
    monkeypatch.setattr(settings, "gumroad_team_product_id", None)
    user = await _mk_user(db_session, plan="FREE")

    httpx_mock, http_client = _gumroad_router({"product_id": EARLY_PRO_50_ID})
    resp = await _activate(client, app_instance, user, "FIFTY-DOLLAR-PRO-KEY", httpx_mock, monkeypatch)

    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == "PRO"
    assert EARLY_PRO_50_ID in _asked_about(http_client), "the $50 Pro product was never asked about"
    await db_session.refresh(user)
    assert user.plan == PlanTier.PRO.value
