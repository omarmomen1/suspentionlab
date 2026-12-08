"""
tests/test_team_pass_grant_audit.py
===================================
A plan grant writes one tamper-evident audit row in the same transaction as the
plan change, and the plan change still commits when that audit row cannot be
written.

Covers:
  1. A Team Pass activation writes exactly one PLAN_GRANTED row carrying the plan,
     the seat count, the product id and the last six characters of the license key,
     and nothing else: no full key, no buyer name, no email, no payment data.
  2. A Pro activation through the same path writes its own row (no seat count).
  3. The grant still commits when the audit write raises, and the failure is logged.
  4. A redemption refused for a key bound to another account writes no row.
"""
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from suspensionlab.backend.api.routes import gumroad_routes
from suspensionlab.backend.config import settings
from suspensionlab.backend.database.models.audit import AuditLog
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.backend.security.jwt_utils import hash_password
from suspensionlab.shared.models import PlanTier


GRANT_EVENT = "PLAN_GRANTED"

# A key whose last six characters are distinctive enough to assert on directly.
TEAM_KEY = "GUMROAD-TEAM-3a7c21"


# ─────────────────────────── helpers ─────────────────────────────────────────

async def _mk_user(db, **kw):
    u = User(
        email=kw.pop("email", f"grantaudit_{uuid.uuid4().hex[:8]}@test.com"),
        password_hash=hash_password("GrantAuditTest123!"),
        name=kw.pop("name", "Grant Audit Tester"),
        **kw,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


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


def _team_pass_payload(product_id: str = "prod_team_test", quantity: int = 5) -> dict:
    return {
        "success": True,
        "uses": 1,
        "purchase": {
            "product_id": product_id,
            "quantity": quantity,
            "is_multiseat_license": True,
            "refunded": False,
            "chargebacked": False,
        },
    }


async def _grant_rows(db):
    """The grant rows, read as plain columns so a later rollback in the same session
    cannot leave the objects expired mid-assertion."""
    res = await db.execute(
        select(
            AuditLog.id,
            AuditLog.user_id,
            AuditLog.event_data,
            AuditLog.hash,
            AuditLog.previous_hash,
        )
        .where(AuditLog.event == GRANT_EVENT)
        .order_by(AuditLog.sequence_number)
    )
    return res.all()


# ─────────────────── 1. One row, with the purchase facts ─────────────────────

@pytest.mark.asyncio
async def test_team_pass_grant_writes_exactly_one_audit_row(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(_team_pass_payload())):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": TEAM_KEY},
        )
    assert resp.status_code == 200, resp.text

    rows = await _grant_rows(db_session)
    assert len(rows) == 1, f"expected exactly one {GRANT_EVENT} row, got {len(rows)}"
    row = rows[0]

    # The row belongs to the buyer and names what was granted, not who paid.
    assert str(row.user_id) == str(user.id)
    assert row.event_data == {
        "plan": PlanTier.ENTERPRISE.value,
        "seats": 5,
        "product_id": "prod_team_test",
        "license_key_suffix": "3a7c21",
    }

    # It is a hash-chained ledger row, the first in the global chain.
    assert row.previous_hash == "GENESIS"
    assert row.hash and len(row.hash) == 64

    # Nothing that could be replayed or that identifies the person leaks in.
    recorded = json.dumps(row.event_data)
    assert TEAM_KEY not in recorded
    assert user.email not in recorded
    assert "Grant Audit Tester" not in recorded


# ─────────────────── 2. The same path records a Pro grant ────────────────────

@pytest.mark.asyncio
async def test_pro_grant_writes_its_own_audit_row(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    payload = {
        "success": True,
        "uses": 1,
        "purchase": {"product_id": "prod_pro_test", "refunded": False, "chargebacked": False},
    }
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(payload)):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": TEAM_KEY},
        )
    assert resp.status_code == 200, resp.text

    rows = await _grant_rows(db_session)
    assert len(rows) == 1
    assert rows[0].event_data == {
        "plan": PlanTier.PRO.value,
        "seats": None,
        "product_id": "prod_pro_test",
        "license_key_suffix": "3a7c21",
    }


# ─────────────────── 3. The grant never fails on the audit ───────────────────

@pytest.mark.asyncio
async def test_grant_commits_when_the_audit_write_raises(
    client, db_session, app_instance, monkeypatch, caplog
):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    user = await _mk_user(db_session, plan="FREE")
    _override_user(app_instance, user)

    async def _audit_down(*args, **kwargs):
        raise RuntimeError("audit ledger unavailable")

    monkeypatch.setattr(gumroad_routes, "record_audit_event", _audit_down)

    caplog.set_level("WARNING", logger="suspensionlab.backend.api.routes.gumroad_routes")
    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(_team_pass_payload())):
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": TEAM_KEY},
        )

    # The grant still lands, in full.
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"] == PlanTier.ENTERPRISE.value
    await db_session.refresh(user)
    assert user.plan == PlanTier.ENTERPRISE.value
    assert user.team_pass_seats == 5
    assert user.gumroad_license_key == TEAM_KEY
    assert user.plan_source == "gumroad"

    # No audit row was written, and the failure was logged rather than swallowed.
    assert await _grant_rows(db_session) == []
    assert "without an audit row" in caplog.text


# ─────────── 4. A refused redemption never reaches the ledger ────────────────

@pytest.mark.asyncio
async def test_refused_redemption_writes_no_audit_row(client, db_session, app_instance, monkeypatch):
    monkeypatch.setattr(settings, "gumroad_product_id", "prod_pro_test")
    monkeypatch.setattr(settings, "gumroad_team_product_id", "prod_team_test")
    first = await _mk_user(db_session, plan="FREE")
    second = await _mk_user(db_session, plan="FREE")
    # Read the id now: the refused request rolls the shared session back, which
    # expires every object loaded in it.
    first_id = str(first.id)

    with patch.object(gumroad_routes, "httpx", _gumroad_httpx_mock(_team_pass_payload())):
        _override_user(app_instance, first)
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": TEAM_KEY},
        )
        assert resp.status_code == 200, resp.text

        # The same key cannot be bound to a second account.
        _override_user(app_instance, second)
        resp = await client.post(
            "/api/v1/billing/verify-license",
            json={"license_key": TEAM_KEY},
        )
    assert resp.status_code == 409, resp.text

    rows = await _grant_rows(db_session)
    assert len(rows) == 1, "a refused redemption must not write an audit row"
    assert str(rows[0].user_id) == first_id

    await db_session.refresh(second)
    assert second.plan == PlanTier.FREE.value
    assert second.gumroad_license_key is None
