"""
Gumroad & Self-Issued License Verification Route
================================================
Handles license key verification for:
  1. Self-issued HMAC-SHA256 signed tokens (`SLPRO-...`)
  2. External Gumroad purchases (`/v2/licenses/verify`)
"""
from __future__ import annotations

import logging
import uuid as _uuid
import hashlib
import hmac
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
import httpx
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError

from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.audit import record_audit_event
from suspensionlab.backend.security.auth import verify_api_key, PlanTier
from suspensionlab.backend.security.license_keys import (
    LicenseConfigError,
    LicenseExpiredError,
    LicenseInvalidError,
    verify_license_key,
)
from suspensionlab.backend.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/billing", tags=["billing-gumroad"])

# Team Pass pricing decision (Dec 2026): $499 per seat per year, one seat minimum.
# The three-seat minimum was cancelled on Dec 7, 2026 and the Gumroad product sells one
# seat, so a single-seat purchase must activate; the minimum only refuses a seat count
# that is zero or negative.
TEAM_PASS_MIN_SEATS = 1

# Audit event written when a license key grants a plan. The audit ledger names its
# events NOUN_VERB (TEAM_ROLE_CHANGED, EXPORT_GENERATED, API_KEY_CREATED), so a
# completed plan grant is PLAN_GRANTED.
_GRANT_AUDIT_EVENT = "PLAN_GRANTED"

# Characters of the license key kept in the audit record: enough to match a key to a
# support conversation, not enough to reuse it. The full key is never recorded.
_LICENSE_KEY_SUFFIX_CHARS = 6


def _license_key_suffix(license_key: str) -> str:
    return license_key[-_LICENSE_KEY_SUFFIX_CHARS:]


# How far the X-Gumroad-Signature timestamp may drift from our clock before the
# ping is refused. Gumroad re-signs every retry with a fresh timestamp, so this
# only ever rejects a replayed or stale delivery.
_PING_SIGNATURE_TOLERANCE_SECONDS = 600


def _purchase_seat_count(purchase: dict) -> int | None:
    """Seats bought with a per-seat (multiseat) Gumroad purchase. None when the
    purchase carries no quantity at all; a zero or negative quantity is returned as
    it stands so the caller can refuse it instead of reading it as one seat."""
    try:
        return int(purchase.get("quantity"))
    except (TypeError, ValueError):
        return None


class LicenseVerificationRequest(BaseModel):
    license_key: str


class LicenseVerificationResponse(BaseModel):
    success: bool
    plan: PlanTier
    message: str


async def _apply_license_upgrade(
    db: AsyncSession,
    user_data: dict | object,
    target_plan: PlanTier,
    license_key: str,
    seats: int | None = None,
    product_id: str | None = None,
) -> LicenseVerificationResponse:
    """Persist plan upgrade, license key binding, and convert any active/expired trial.

    The grant and its audit record commit in one transaction, and the grant still
    commits when the audit record cannot be written.
    """
    raw_uid = user_data.get("user_id") if isinstance(user_data, dict) else getattr(user_data, "user_id", None)
    user_id = _uuid.UUID(str(raw_uid))

    async def _stage_grant() -> User:
        """Apply the whole grant to the session without committing it."""
        result = await db.execute(select(User).where(User.id == user_id).with_for_update())
        user_model = result.scalar_one_or_none()

        if not user_model:
            raise HTTPException(status_code=404, detail="User not found.")

        user_model.plan = target_plan.value
        user_model.gumroad_license_key = license_key
        # Pass B: record entitlement provenance so a later Stripe subscription.deleted
        # can never downgrade a Gumroad/SLPRO entitlement.
        user_model.plan_source = "gumroad" if not license_key.startswith("SLPRO-") else "license_key"
        # A fresh activation clears any recorded end-of-period from an earlier,
        # cancelled subscription under a different license key.
        user_model.plan_ends_at = None

        if target_plan == PlanTier.ENTERPRISE:
            # The seat count bought with a Gumroad Team Pass becomes the cap on the
            # user's team (copied onto the team at creation in teams_routes.py).
            if seats is not None:
                user_model.team_pass_seats = seats
            # A new Team Pass restores teams this user owns that a previous refund or
            # cancellation already ended, mirroring the organization handling below.
            owned_teams = await db.execute(select(Team).where(Team.owner_id == user_model.id))
            for team in owned_teams.scalars().all():
                team.plan = PlanTier.ENTERPRISE.value
                team.plan_ends_at = None
                if seats is not None:
                    team.seat_count = seats

        if user_model.organization_id:
            org_res = await db.execute(
                select(Organization).where(Organization.id == user_model.organization_id)
            )
            org = org_res.scalar_one_or_none()
            if org and org.plan in (PlanTier.TRIAL.value, PlanTier.FREE.value, PlanTier.PRO.value):
                if org.plan != PlanTier.ENTERPRISE.value or target_plan == PlanTier.ENTERPRISE:
                    org.plan = target_plan.value
                    org.subscription_status = "active"

        trial_cond = Trial.user_id == user_model.id
        if user_model.organization_id:
            trial_cond = or_(trial_cond, Trial.organization_id == user_model.organization_id)
        trials_res = await db.execute(
            select(Trial).where(trial_cond, Trial.deleted_at.is_(None))
        )
        for trial in trials_res.scalars().all():
            trial.status = "CONVERTED"

        return user_model

    user_model = await _stage_grant()
    organization_id = str(user_model.organization_id) if user_model.organization_id else None

    # A key already bound to another account is refused here, before the audit is
    # attempted, so a refused redemption never reaches the ledger or its outbox.
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="License key already redeemed.")

    # record_audit_event commits this session, so the grant staged above and its
    # audit row land in one transaction: a grant cannot be written without the
    # record of it.
    try:
        await record_audit_event(
            db=db,
            event_type=_GRANT_AUDIT_EVENT,
            user_id=str(user_id),
            organization_id=organization_id,
            artifact_id=str(user_id),
            metadata={
                "plan": target_plan.value,
                "seats": seats,
                "product_id": product_id,
                "license_key_suffix": _license_key_suffix(license_key),
            },
        )
    except Exception as audit_error:
        # The grant must never fail because its audit record could not be written:
        # re-apply it on a fresh transaction and commit it on its own. The failure
        # is logged, and record_audit_event has already queued the event in the
        # audit outbox for a retry.
        logger.warning(
            "Plan %s granted to user %s without an audit row: %s",
            target_plan.value,
            user_id,
            audit_error,
        )
        await db.rollback()
        await _stage_grant()
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(status_code=409, detail="License key already redeemed.")

    return LicenseVerificationResponse(
        success=True,
        plan=target_plan,
        message=f"License verified successfully! Your account has been upgraded to {target_plan.value}.",
    )


def _product_id_list(raw: str | None) -> list[str]:
    """Parse a Gumroad product-id setting into the ids it names.

    Gumroad cannot convert a one-time product into a membership product, so
    replacing a product means publishing a new one under a new id. Both id
    settings accept a comma-separated list, which lets the old and the new
    product be valid at the same time during the switch: keys already sold on
    the old product still activate, and cancellation notifications for old
    subscriptions are still accepted.

    Order is preserved and duplicates are dropped, so the first id is the one
    a caller sees first and a repeated id is never tried twice.
    """
    ids: list[str] = []
    for chunk in (raw or "").split(","):
        pid = chunk.strip()
        if pid and pid not in ids:
            ids.append(pid)
    return ids


def _configured_pro_product_ids() -> list[str]:
    return _product_id_list(settings.gumroad_product_id)


def _configured_team_product_ids() -> list[str]:
    return _product_id_list(settings.gumroad_team_product_id)


def _configured_product_ids() -> list[str]:
    """Every product id this server maps to a plan (Pro or Team Pass)."""
    ids = _configured_pro_product_ids()
    for tid in _configured_team_product_ids():
        if tid not in ids:
            ids.append(tid)
    return ids


def _build_gumroad_verify_candidates(license_key: str) -> list[tuple[PlanTier, dict[str, str]]]:
    """Build ordered (target_plan, payload) candidates for Gumroad license verification.

    One candidate per configured product id. The permalink is used only when no
    product id is configured at all, which is the pre-existing fallback.
    """
    pro_ids = _configured_pro_product_ids()
    team_ids = _configured_team_product_ids()
    permalink = (settings.gumroad_product_permalink or "").strip()

    candidates: list[tuple[PlanTier, dict[str, str]]] = []
    for pro_id in pro_ids:
        candidates.append((PlanTier.PRO, {"product_id": pro_id, "license_key": license_key, "increment_uses_count": "false"}))
    if not pro_ids and permalink:
        candidates.append((PlanTier.PRO, {"product_permalink": permalink, "license_key": license_key, "increment_uses_count": "false"}))

    for team_id in team_ids:
        if team_id not in pro_ids:
            candidates.append((PlanTier.ENTERPRISE, {"product_id": team_id, "license_key": license_key, "increment_uses_count": "false"}))

    return candidates


async def _verify_with_gumroad(license_key: str) -> tuple[dict, PlanTier]:
    """Verify a Gumroad license against every configured product id.

    The plan comes from the product the purchase actually belongs to, never from
    the position of that product in the configured list. A purchase Gumroad
    accepts for a product this server does not map to a plan is refused with the
    product id named, rather than being granted or downgraded silently.
    """
    candidates = _build_gumroad_verify_candidates(license_key)
    if not candidates:
        raise HTTPException(status_code=503, detail="Gumroad configuration is missing.")

    url = "https://api.gumroad.com/v2/licenses/verify"
    pro_ids = _configured_pro_product_ids()
    team_ids = _configured_team_product_ids()

    async with httpx.AsyncClient() as client:
        for candidate_plan, payload in candidates:
            try:
                resp = await client.post(url, data=payload, timeout=10.0)
                data = resp.json()
            except Exception as e:
                logger.error("Failed to reach Gumroad API: %s", e)
                raise HTTPException(status_code=502, detail="Failed to verify license with Gumroad.")

            if data.get("success"):
                purchase = data.get("purchase", {}) or {}
                purchase_product_id = str(purchase.get("product_id") or "").strip()
                if purchase_product_id and purchase_product_id in team_ids:
                    return data, PlanTier.ENTERPRISE
                if purchase_product_id and purchase_product_id in pro_ids:
                    return data, PlanTier.PRO
                if "product_permalink" in payload:
                    # The permalink lookup pins no product id; the purchase is the
                    # one that permalink names, so the candidate's plan stands.
                    return data, candidate_plan
                logger.error(
                    "Gumroad accepted a license for product id %r, which is not configured here.",
                    purchase_product_id,
                )
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Gumroad accepted this license key for product id {purchase_product_id!r}, "
                        "which this server does not map to a SuspensionLab plan. The key was not "
                        f"redeemed and no plan was changed. Product ids configured here: "
                        f"{', '.join(_configured_product_ids()) or 'none'}."
                    ),
                )

    tried = [p["product_id"] for _plan, p in candidates if "product_id" in p]
    raise HTTPException(
        status_code=400,
        detail=(
            "Gumroad did not accept this license key for any SuspensionLab product configured on "
            f"this server (product ids tried: {', '.join(tried) if tried else 'none, the permalink fallback was used'}). "
            "The key was not redeemed and no plan was changed. If you have just bought a new "
            "membership, the store may not be configured for it yet - email "
            "support@suspensionlab.pro with your license key and we will activate it."
        ),
    )


@router.post("/verify-license", response_model=LicenseVerificationResponse)
@router.post("/gumroad/verify-license", response_model=LicenseVerificationResponse)
async def verify_gumroad_license(
    req: LicenseVerificationRequest,
    user_data: dict = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Verifies a self-issued `SLPRO-` signed license key or a Gumroad License Key.
    If valid, upgrades the user to the licensed plan (PRO or ENTERPRISE).
    """
    license_key = (req.license_key or "").strip()
    if not license_key:
        raise HTTPException(status_code=400, detail="License key is required.")

    # Self-issued signed license key path (SLPRO-PRO-... / SLPRO-ENT-...)
    if license_key.startswith("SLPRO-"):
        try:
            verified = verify_license_key(license_key)
        except LicenseConfigError as exc:
            logger.error("License signing key misconfigured: %s", exc)
            raise HTTPException(status_code=503, detail="License verification is not configured.")
        except LicenseExpiredError:
            raise HTTPException(status_code=400, detail="This license key has expired.")
        except LicenseInvalidError:
            raise HTTPException(status_code=400, detail="Invalid or tampered license key.")

        existing = await db.execute(
            select(User.id).where(User.gumroad_license_key == license_key)
        )
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="License key already redeemed.")

        return await _apply_license_upgrade(db, user_data, verified.plan, license_key)

    data, target_plan = await _verify_with_gumroad(license_key)

    # Check if the license is refunded or cancelled
    purchase = data.get("purchase", {})
    if purchase.get("refunded") or purchase.get("chargebacked"):
        raise HTTPException(status_code=400, detail="This license key has been refunded and is no longer active.")

    if purchase.get("subscription_failed_at"):
        raise HTTPException(status_code=400, detail="The subscription for this license has failed.")

    # Team Pass is $499 per seat/year with a one-seat minimum. Gumroad's seat picker
    # starts at 1, and the minimum was three until Dec 7, 2026; the only purchase this
    # refuses now is one that states a seat count of zero or less, because that is not a
    # seat at all. The key is not redeemed when it is refused.
    seats: int | None = None
    if target_plan == PlanTier.ENTERPRISE:
        bought = _purchase_seat_count(purchase)
        seats = 1 if bought is None else bought
        if seats < TEAM_PASS_MIN_SEATS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Team Pass covers at least {TEAM_PASS_MIN_SEATS} seat, and this purchase "
                    f"states {seats}. The key was not redeemed. Open the purchase in your "
                    f"Gumroad library, set the seat count to at least {TEAM_PASS_MIN_SEATS}, "
                    f"then activate again - or email enterprise@suspensionlab.pro with your "
                    f"license key and we will sort it out."
                ),
            )

    # Note: the old `uses > 1` reuse check was dead code (the verify call always
    # sends increment_uses_count=false). Reuse is enforced atomically by the
    # uq_users_gumroad_license_key constraint -> 409 above.

    return await _apply_license_upgrade(
        db,
        user_data,
        target_plan,
        license_key,
        seats=seats,
        product_id=purchase.get("product_id"),
    )


def _ping_signature_valid(raw_body: bytes, header: str, secret: str) -> bool:
    """Verify Gumroad's ``X-Gumroad-Signature: t=<unix>,v1=<hex>`` header.

    ``v1`` is the hex HMAC-SHA256 of ``b"<t>." + raw_body`` keyed with the ping
    secret. The raw bytes are signed, never a re-encoded copy, because form
    field order and whitespace both change the digest. A timestamp outside the
    window is refused so a captured ping cannot be replayed indefinitely.
    """
    parts: dict[str, str] = {}
    for chunk in (header or "").split(","):
        if "=" in chunk:
            key, value = chunk.split("=", 1)
            parts[key.strip()] = value.strip()
    timestamp = parts.get("t")
    signature = parts.get("v1")
    if not timestamp or not signature:
        return False
    try:
        signed_at = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - signed_at) > _PING_SIGNATURE_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(
        secret.encode(),
        f"{timestamp}.".encode() + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.lower())


def _truthy(val) -> bool:
    return str(val).strip().lower() in ("1", "true", "yes")


def _parse_gumroad_timestamp(raw: str) -> datetime | None:
    try:
        ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


async def _fetch_gumroad_purchase(product_id: str, license_key: str) -> dict | None:
    """Server-to-server re-verification of a license against one configured product.
    Returns the purchase dict, or None when Gumroad says the key is not valid."""
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://api.gumroad.com/v2/licenses/verify",
                data={"product_id": product_id, "license_key": license_key, "increment_uses_count": "false"},
                timeout=10.0,
            )
            data = resp.json()
    except Exception as e:
        logger.error("Failed to reach Gumroad API: %s", e)
        raise HTTPException(status_code=502, detail="Failed to verify license with Gumroad.")
    if not data.get("success"):
        return None
    return data.get("purchase", {}) or {}


async def _handle_gumroad_subscription_end(
    db: AsyncSession,
    form,
    resource_name: str,
) -> dict:
    """Handle Gumroad "cancellation" / "subscription_ended" resource notifications.

    These only arrive at a post_url registered through Gumroad's resource
    subscription API (the classic Ping endpoint receives sale pings only), and
    the subscription payload carries no seller_id: just license_key, product_id
    and dates. Both the license key and the product id are knowable by the buyer,
    so the payload itself proves nothing. It is treated purely as a trigger: the
    license is re-verified against Gumroad's API and the end date is taken from
    Gumroad's response, never from the ping body.

    On a normal buyer cancellation Gumroad sets cancelled_at to the end of the
    paid period (the subscription stays alive until then), so the entitlement is
    recorded to end at that timestamp rather than immediately. subscription_ended
    carries ended_at, the moment access officially stopped. If Gumroad's own data
    has no such date the subscription is not in that state (stale or forged ping)
    and the plan is left untouched; we never invent a date.
    """
    license_key = str(form.get("license_key", "") or "").strip()
    product_id = str(form.get("product_id", "") or "").strip()

    known_products = _configured_product_ids()
    if not license_key or not product_id:
        logger.warning("Gumroad %s rejected: missing product_id or license_key.", resource_name)
        raise HTTPException(
            status_code=403,
            detail=f"Gumroad {resource_name} notification is missing its product_id or license_key.",
        )
    if product_id not in known_products:
        logger.warning(
            "Gumroad %s rejected: product id %r is not configured here (configured: %s).",
            resource_name, product_id, ", ".join(known_products) or "none",
        )
        raise HTTPException(
            status_code=403,
            detail=(
                f"Gumroad {resource_name} notification refused: product id {product_id!r} is not a "
                f"SuspensionLab product configured on this server (configured: "
                f"{', '.join(known_products) or 'none'}). Nothing was changed."
            ),
        )

    result = await db.execute(
        select(User).where(User.gumroad_license_key == license_key).with_for_update()
    )
    user_model = result.scalar_one_or_none()
    if not user_model:
        # Unknown key: acknowledge so Gumroad stops retrying.
        logger.warning("Gumroad %s for unknown license key ending ...%s", resource_name, license_key[-4:])
        return {"received": True}

    purchase = await _fetch_gumroad_purchase(product_id, license_key)
    if purchase is None:
        logger.warning(
            "Gumroad %s: license re-verification failed for key ending ...%s; ignoring.",
            resource_name, license_key[-4:],
        )
        return {"received": True}

    field = "subscription_cancelled_at" if resource_name == "cancellation" else "subscription_ended_at"
    raw_end = str(purchase.get(field) or "").strip()
    ends_at = _parse_gumroad_timestamp(raw_end) if raw_end else None
    if ends_at is None:
        logger.warning(
            "Gumroad %s: verified purchase for user %s has no %s; plan left untouched.",
            resource_name, user_model.id, field,
        )
        return {"received": True}

    if user_model.plan_source in (None, "gumroad", "license_key"):
        user_model.plan_ends_at = ends_at
        owned = await db.execute(select(Team).where(Team.owner_id == user_model.id))
        for team in owned.scalars().all():
            team.plan_ends_at = ends_at
        await db.commit()
        logger.info(
            "Gumroad %s: user %s and owned teams keep %s until %s.",
            resource_name, user_model.id, user_model.plan, ends_at.isoformat(),
        )
    else:
        logger.warning(
            "Gumroad %s: user %s entitlement source is '%s'; leaving plan untouched.",
            resource_name, user_model.id, user_model.plan_source,
        )

    return {"received": True}


@router.post("/gumroad/ping")
async def gumroad_ping(
    request: Request,
    db: AsyncSession = Depends(get_db_dependency),
):
    """
    Gumroad Ping webhook (Pass B): revokes the plan when a purchase is
    refunded or charged back. Authenticated by matching the ping's seller_id
    against the configured GUMROAD_SELLER_ID.

    When GUMROAD_PING_SECRET is set, every Ping-URL delivery must also carry a
    valid X-Gumroad-Signature header (Gumroad Settings > Advanced > "Sign my
    pings"). The signature is computed over the raw request bytes, so the body
    is read once here and parsed from those bytes.
    """
    raw_body = await request.body()
    form = {
        key: values[0] if values else ""
        for key, values in parse_qs(
            raw_body.decode("utf-8", "replace"), keep_blank_values=True
        ).items()
    }

    # Subscription resource notifications ("cancellation", "subscription_ended")
    # use a different payload without seller_id; they are authenticated inside
    # the handler by re-verifying the license against Gumroad's API. Gumroad does
    # not sign resource-subscription notifications with the Ping secret, so the
    # signature check below does not apply to them.
    resource_name = str(form.get("resource_name", "") or "").strip()
    if resource_name in ("cancellation", "subscription_ended"):
        return await _handle_gumroad_subscription_end(db, form, resource_name)

    ping_secret = (settings.gumroad_ping_secret or "").strip()
    if ping_secret:
        signature = request.headers.get("X-Gumroad-Signature", "")
        if not _ping_signature_valid(raw_body, signature, ping_secret):
            logger.warning("Gumroad ping rejected: missing or invalid X-Gumroad-Signature.")
            raise HTTPException(status_code=400, detail="Invalid ping signature.")

    seller_id = (settings.gumroad_seller_id or "").strip()
    if not seller_id:
        logger.error("GUMROAD_SELLER_ID is not configured; refusing Gumroad ping.")
        raise HTTPException(status_code=503, detail="Gumroad ping is not configured.")

    if str(form.get("seller_id", "")).strip() != seller_id:
        logger.warning("Gumroad ping rejected: seller_id mismatch.")
        raise HTTPException(status_code=403, detail="Invalid seller_id.")

    license_key = str(form.get("license_key", "") or "").strip()
    refunded = _truthy(form.get("refunded"))
    chargebacked = _truthy(form.get("chargebacked")) or _truthy(form.get("disputed"))

    if not (refunded or chargebacked):
        # Sale pings need no action; cancellations arrive as subscription
        # resource notifications and are handled above.
        return {"received": True}

    if not license_key:
        logger.warning("Gumroad refund/chargeback ping without license_key; no action taken.")
        return {"received": True}

    result = await db.execute(
        select(User).where(User.gumroad_license_key == license_key).with_for_update()
    )
    user_model = result.scalar_one_or_none()
    if not user_model:
        # Unknown key: acknowledge so Gumroad stops retrying.
        logger.warning("Gumroad ping for unknown license key ending ...%s", license_key[-4:])
        return {"received": True}

    if user_model.plan_source in (None, "gumroad", "license_key"):
        user_model.plan = PlanTier.FREE.value
        user_model.plan_source = None
        user_model.plan_ends_at = None
        if user_model.organization_id:
            org_res = await db.execute(
                select(Organization).where(Organization.id == user_model.organization_id)
            )
            org = org_res.scalar_one_or_none()
            if org and org.plan in (PlanTier.PRO.value, PlanTier.ENTERPRISE.value):
                org.plan = PlanTier.FREE.value
                org.subscription_status = "refunded" if refunded else "chargebacked"
        # A refunded owner's team must not keep ENTERPRISE: every member inherits
        # the team's plan, so the team row is ended with the buyer's entitlement.
        owned = await db.execute(select(Team).where(Team.owner_id == user_model.id))
        for team in owned.scalars().all():
            team.plan = PlanTier.FREE.value
            team.plan_ends_at = None
        await db.commit()
        logger.info(
            "Gumroad ping: downgraded user %s to FREE (%s).",
            user_model.id, "refunded" if refunded else "chargebacked",
        )
    else:
        logger.warning(
            "Gumroad ping: user %s entitlement source is '%s'; leaving plan untouched.",
            user_model.id, user_model.plan_source,
        )

    return {"received": True}
