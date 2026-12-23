"""
backend/api/routes/traffic_routes.py
====================================
First-party page-view measurement, and the one page that reads it.

Two routers, deliberately separate:

* ``public_router`` — ``POST /traffic/pageview``. Unauthenticated, because a
  visitor reading the landing page has no account yet. It records an arrival:
  the path, the ?ref= tag the link carried, the referring host, a daily-salted
  hash of a tab-scoped id, and whether the user agent looked like a crawler.
  It records no address, no cookie, no user agent string and no user id.

* ``admin_router`` — ``GET /admin/traffic/summary``. Requires an authenticated
  user who is the global admin (``User.is_admin``). Not an organization admin:
  this is site traffic, not customer data, and no customer may read it.

Why this exists at all: Render's free plan generates no HTTP request logs
(Pro-only), the studio writes nothing per page request, and the API's own
request log deliberately drops the query string and sees only the proxy
address. So a visit could not be counted at all before this route.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.config import settings
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.traffic import TrafficPageView
from suspensionlab.backend.security.auth import UserContext, verify_api_key

public_router = APIRouter(prefix="/traffic", tags=["traffic"])
admin_router = APIRouter(prefix="/admin/traffic", tags=["admin-traffic"])

#: Paths the beacon must never report, and the API refuses if it does. The
#: telemetry page's whole argument is that the uploaded file never leaves the
#: browser, so nothing about a visit there is counted either.
EXCLUDED_PATH_PREFIXES = ("/telemetry", "/admin", "/api", "/_next")

#: Crawlers, link unfurlers and headless browsers. This is a coarse screen on
#: purpose: it decides only whether an arrival is counted in the headline, and
#: every excluded arrival is reported as a number, never hidden.
_BOT_UA = re.compile(
    r"(bot\b|crawler|spider|slurp|curl/|wget/|python-requests|httpx/|aiohttp|"
    r"headlesschrome|phantomjs|puppeteer|playwright|lighthouse|facebookexternalhit|"
    r"whatsapp/|telegrambot|slackbot|discordbot|bingpreview|applebot|google-inspectiontool)",
    re.IGNORECASE,
)

_SOURCE_RE = re.compile(r"[^a-z0-9._-]+")
_PATH_RE = re.compile(r"^/[A-Za-z0-9\-._~/]*$")


class PageViewIn(BaseModel):
    """What the page reports. Every field is optional except the path."""

    path: str = Field(..., max_length=512)
    source: Optional[str] = Field(default=None, max_length=64)
    referrer_host: Optional[str] = Field(default=None, max_length=255)
    session: Optional[str] = Field(default=None, max_length=64)


def _normalise_path(raw: str) -> str:
    """Return a countable path, or raise 400 with the reason.

    A path that carries a query string is refused rather than trimmed: our own
    beacon never sends one, so its presence means something else is posting.
    """
    path = (raw or "").strip()
    if not path.startswith("/"):
        raise HTTPException(status_code=400, detail="path must be site-relative and start with '/'.")
    if "?" in path or "#" in path:
        raise HTTPException(status_code=400, detail="path must not carry a query string or fragment.")
    if not _PATH_RE.match(path):
        raise HTTPException(status_code=400, detail="path contains characters this endpoint does not accept.")
    if path != "/":
        path = path.rstrip("/") or "/"
    for prefix in EXCLUDED_PATH_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            raise HTTPException(status_code=400, detail=f"{prefix} arrivals are not counted.")
    return path


def _normalise_source(raw: Optional[str]) -> Optional[str]:
    """Reduce a ?ref= tag to a countable token. A bad tag loses the tag, not the view."""
    if not raw:
        return None
    token = _SOURCE_RE.sub("-", raw.strip().lower()).strip("-._")
    return token[:64] or None


def _referrer_host(raw: Optional[str], self_host: str) -> Optional[str]:
    """Host of the referring page, never the full URL, and never our own host."""
    if not raw:
        return None
    try:
        parts = urlsplit(raw if "//" in raw else f"//{raw}")
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if not host or host == (self_host or "").lower():
        return None
    return host[:255]


def _is_bot(user_agent: str) -> bool:
    """A request with no user agent at all is treated as automation."""
    if not user_agent or len(user_agent.strip()) < 8:
        return True
    return bool(_BOT_UA.search(user_agent))


def _session_hash(session: Optional[str]) -> Optional[str]:
    """One-way, daily-rotating hash of the tab-scoped id.

    Rotating the salt at UTC midnight is what keeps the column from becoming a
    long-lived identifier: the same tab is a different hash tomorrow, so no
    cross-day history can be rebuilt from this table.
    """
    if not session:
        return None
    salt = getattr(settings, "jwt_secret_key", None) or "suspensionlab-pageview"
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    digest = hmac.new(salt.encode("utf-8"), f"{day}|{session}".encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:32]


@public_router.post("/pageview", status_code=status.HTTP_204_NO_CONTENT)
async def record_pageview(
    payload: PageViewIn,
    request: Request,
    db: AsyncSession = Depends(get_db_dependency),
) -> Response:
    """Record one page arrival. Answers 204 and never reflects anything back."""
    path = _normalise_path(payload.path)
    self_host = (request.headers.get("host") or "").split(":")[0]
    view = TrafficPageView(
        path=path,
        source=_normalise_source(payload.source),
        referrer_host=_referrer_host(payload.referrer_host, self_host),
        session_hash=_session_hash(payload.session),
        is_bot=_is_bot(request.headers.get("user-agent", "")),
    )
    db.add(view)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Admin view ──────────────────────────────────────────────────────────────

class DailyRow(BaseModel):
    day: str
    views: int
    sessions: int


class CountRow(BaseModel):
    label: str
    views: int


class TrafficSummary(BaseModel):
    window_days: int
    generated_at: str
    views: int
    sessions: int
    bot_views_excluded: int
    first_recorded_at: Optional[str]
    by_day: List[DailyRow]
    top_pages: List[CountRow]
    top_sources: List[CountRow]
    counts: List[str]
    does_not_count: List[str]


def _require_global_admin(user: UserContext) -> UserContext:
    """Site traffic is the owner's alone: an organization admin is refused."""
    if not getattr(user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Site traffic is visible to the owner account only.",
        )
    return user


@admin_router.get("/summary", response_model=TrafficSummary)
async def traffic_summary(
    days: int = Query(default=7, ge=1, le=90),
    db: AsyncSession = Depends(get_db_dependency),
    user: UserContext = Depends(verify_api_key),
) -> TrafficSummary:
    """Page arrivals over the last `days` days, for the admin dashboard."""
    _require_global_admin(user)
    since = datetime.now(timezone.utc) - timedelta(days=days)

    day_col = func.date(TrafficPageView.ts).label("day")
    by_day_rows = (
        await db.execute(
            select(day_col, func.count().label("views"), func.count(distinct(TrafficPageView.session_hash)))
            .where(TrafficPageView.ts >= since, TrafficPageView.is_bot.is_(False))
            .group_by(day_col)
            .order_by(day_col)
        )
    ).all()

    top_page_rows = (
        await db.execute(
            select(TrafficPageView.path, func.count().label("views"))
            .where(TrafficPageView.ts >= since, TrafficPageView.is_bot.is_(False))
            .group_by(TrafficPageView.path)
            .order_by(func.count().desc())
            .limit(15)
        )
    ).all()

    source_col = func.coalesce(TrafficPageView.source, "(no tag)").label("source")
    top_source_rows = (
        await db.execute(
            select(source_col, func.count().label("views"))
            .where(TrafficPageView.ts >= since, TrafficPageView.is_bot.is_(False))
            .group_by(source_col)
            .order_by(func.count().desc())
            .limit(15)
        )
    ).all()

    totals = (
        await db.execute(
            select(
                func.count().label("all_rows"),
                func.min(TrafficPageView.ts).label("first_ts"),
            ).where(TrafficPageView.ts >= since)
        )
    ).one()

    # Sessions are tabs that read a page, so a crawler's tab is not one of them.
    # Counted with the same filter as the views above, never from the unfiltered
    # rows: a bot that carried a tab id would otherwise be a session on the card.
    session_count = (
        await db.execute(
            select(func.count(distinct(TrafficPageView.session_hash))).where(
                TrafficPageView.ts >= since,
                TrafficPageView.is_bot.is_(False),
            )
        )
    ).scalar()

    human_rows = sum(row[1] for row in by_day_rows)
    bot_rows = int(totals.all_rows or 0) - human_rows

    return TrafficSummary(
        window_days=days,
        generated_at=datetime.now(timezone.utc).isoformat(),
        views=human_rows,
        sessions=int(session_count or 0),
        bot_views_excluded=max(bot_rows, 0),
        first_recorded_at=totals.first_ts.isoformat() if totals.first_ts else None,
        by_day=[
            DailyRow(day=str(row[0]), views=int(row[1]), sessions=int(row[2] or 0))
            for row in by_day_rows
        ],
        top_pages=[CountRow(label=row[0], views=int(row[1])) for row in top_page_rows],
        top_sources=[CountRow(label=row[0], views=int(row[1])) for row in top_source_rows],
        counts=[
            "A page view: one arrival at a page in this app, reported by that page after it loaded.",
            "A session: the pages one tab opened, grouped by a random id the tab keeps in sessionStorage and we store only as a daily hash. Two tabs are two sessions.",
            "A source: the ?ref= tag in the link somebody followed. Nothing else can tell us where an arrival came from.",
        ],
        does_not_count=[
            "People. There is no cookie and no login check here, so one person reading three pages is three views and a returning visitor is not recognised.",
            "Visitors' addresses. The address our servers see is Render's proxy, not the reader, so none is recorded and none is shown. The audit log's address column has the same problem and is not used by this page.",
            "Referrers other than the tag. Our stack captures no referrer header, so an untagged arrival from a forum reads as (no tag).",
            "Crawlers and automation, counted separately and left out of every number above.",
            "A number nobody can inflate. The endpoint that records an arrival answers any browser, so a script could post arrivals that never happened. Read the figures as a guide to what is being read, not as an audited count, and nothing is priced or billed from them.",
            "Anything before this shipped. Render's free plan keeps no request logs, so the record starts at the first deploy that carried this code.",
        ],
    )
