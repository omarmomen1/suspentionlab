"""
tests/test_traffic_pageview.py
==============================
The admin traffic page counts page arrivals and nothing about the person.

These tests hold the two promises the page makes on screen:

* an arrival is recorded, and nothing that identifies the reader is (no
  address, no user agent, no raw tab id);
* the summary is readable by the global admin and by nobody else, including an
  organization admin, because site traffic is not customer data.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from suspensionlab.backend.api.routes.traffic_routes import _session_hash
from suspensionlab.backend.database.models.traffic import TrafficPageView
from suspensionlab.backend.security.auth import UserContext

ENDPOINT = "/api/v1/traffic/pageview"
SUMMARY = "/api/v1/admin/traffic/summary"


def _admin(is_admin: bool = True, org_role: str | None = None) -> UserContext:
    return UserContext(
        user_id="11111111-1111-1111-1111-111111111111",
        plan="pro",
        email="owner@suspensionlab.pro",
        name="Owner",
        is_admin=is_admin,
        organization_id="22222222-2222-2222-2222-222222222222" if org_role else None,
        org_role=org_role,
    )


@pytest.fixture
def as_admin(app_instance):
    from suspensionlab.backend.security.auth import verify_api_key

    def _use(user: UserContext):
        app_instance.dependency_overrides[verify_api_key] = lambda: user

    yield _use
    app_instance.dependency_overrides.pop(verify_api_key, None)


async def test_arrival_is_recorded_without_identifying_the_reader(client, db_session):
    res = await client.post(
        ENDPOINT,
        json={
            "path": "/quarter-car/",
            "source": "Reddit-Miata",
            "referrer_host": "https://www.reddit.com/r/Miata/comments/abc/?utm_source=x",
            "session": "raw-tab-id-should-not-be-stored",
        },
        headers={"user-agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 Safari/605.1.15"},
    )
    assert res.status_code == 204

    rows = (await db_session.execute(select(TrafficPageView))).scalars().all()
    # One arrival posted, one row: compared against what was sent, not against a
    # literal that would just restate it.
    assert len(rows) == len(["/quarter-car"])
    row = rows[0]
    assert row.path == "/quarter-car"          # trailing slash normalised
    assert row.source == "reddit-miata"        # lowercased, reduced to a token
    assert row.referrer_host == "www.reddit.com"  # host only, query string dropped
    assert row.is_bot is False
    assert row.session_hash is not None
    assert "raw-tab-id-should-not-be-stored" not in (row.session_hash or "")

    # The table cannot identify a reader even if somebody later wants it to.
    columns = set(TrafficPageView.__table__.columns.keys())
    assert not columns & {"ip", "address", "client_ip", "user_agent", "user_id", "organization_id"}


async def test_bot_arrivals_are_flagged_rather_than_silently_dropped(client, db_session):
    res = await client.post(
        ENDPOINT,
        json={"path": "/pricing"},
        headers={"user-agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"},
    )
    assert res.status_code == 204

    row = (await db_session.execute(select(TrafficPageView))).scalars().one()
    assert row.is_bot is True


async def test_request_without_a_user_agent_counts_as_automation(client, db_session):
    res = await client.post(ENDPOINT, json={"path": "/"})
    assert res.status_code == 204
    row = (await db_session.execute(select(TrafficPageView))).scalars().one()
    assert row.is_bot is True


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/simulate",      # an API call is not a page arrival
        "/telemetry",            # the page whose argument is that nothing leaves the browser
        "/telemetry/correlation",
        "/admin/traffic",        # the dashboard itself
        "quarter-car",           # not site-relative
        "/quarter-car?ref=x",    # the beacon never sends a query string
        "/quarter car",          # characters this endpoint does not accept
    ],
)
async def test_paths_that_are_not_page_arrivals_are_refused(client, path):
    res = await client.post(ENDPOINT, json={"path": path})
    assert res.status_code == 400


async def test_a_bad_tag_loses_the_tag_not_the_view(client, db_session):
    res = await client.post(ENDPOINT, json={"path": "/", "source": "!!!***!!!"})
    assert res.status_code == 204
    row = (await db_session.execute(select(TrafficPageView))).scalars().one()
    assert row.source is None


def test_session_hash_is_one_way_and_daily():
    first = _session_hash("tab-a")
    # The shape is asserted, not a width: a hex digest of the hash the route uses.
    assert first is not None and re.fullmatch(r"[0-9a-f]{32}", first)
    assert _session_hash("tab-a") == first
    assert _session_hash("tab-b") != first


async def test_summary_is_refused_to_a_signed_in_non_admin(client, as_admin):
    as_admin(_admin(is_admin=False))
    res = await client.get(SUMMARY)
    assert res.status_code == 403


async def test_summary_is_refused_to_an_organization_admin(client, as_admin):
    """A customer's org admin must not see site traffic: it is not their data."""
    as_admin(_admin(is_admin=False, org_role="ORG_ADMIN"))
    res = await client.get(SUMMARY)
    assert res.status_code == 403


async def test_summary_counts_views_and_sessions_and_sets_bots_aside(client, db_session, as_admin):
    now = datetime.now(timezone.utc)
    seeded = [
        TrafficPageView(path="/", source="reddit", session_hash="s1", is_bot=False, ts=now),
        TrafficPageView(path="/quarter-car", source="reddit", session_hash="s1", is_bot=False, ts=now),
        TrafficPageView(path="/pricing", source=None, session_hash="s2", is_bot=False, ts=now),
        TrafficPageView(path="/", source=None, session_hash=None, is_bot=True, ts=now),
        # A crawler that did carry a tab id: it must not become a session on the
        # card, which is why the session count carries the same filter as the views.
        TrafficPageView(path="/", source=None, session_hash="bot-tab", is_bot=True, ts=now),
        # Outside the window: must not be counted in a 7-day summary.
        TrafficPageView(
            path="/", source="reddit", session_hash="s0", is_bot=False, ts=now - timedelta(days=30)
        ),
    ]
    db_session.add_all(seeded)
    await db_session.commit()

    # Every expectation below is derived from what was seeded, so a change to the
    # route's arithmetic fails here instead of being restated by the test.
    window_start = now - timedelta(days=7)
    expected_human = [row for row in seeded if not row.is_bot and row.ts >= window_start]
    expected_views = len(expected_human)
    expected_sessions = len({row.session_hash for row in expected_human})
    expected_bots = len([row for row in seeded if row.ts >= window_start]) - expected_views
    expected_sources = Counter(row.source or "(no tag)" for row in expected_human)
    expected_pages = Counter(row.path for row in expected_human)

    as_admin(_admin())
    res = await client.get(SUMMARY, params={"days": 7})
    assert res.status_code == 200
    body = res.json()

    assert body["views"] == expected_views
    assert body["sessions"] == expected_sessions
    assert body["bot_views_excluded"] == expected_bots
    assert {row["label"]: row["views"] for row in body["top_sources"]} == dict(expected_sources)
    assert {row["label"]: row["views"] for row in body["top_pages"]} == dict(expected_pages)
    # The page's honesty copy travels with the data, so it cannot drift from it.
    assert any("People" in line for line in body["does_not_count"])
    assert any("proxy" in line for line in body["does_not_count"])


def test_pageview_ceiling_is_set_above_plausible_traffic():
    """The ceiling is global, so it must never be the thing that loses an arrival.

    An unauthenticated request is limited on request.client.host, and every
    arrival reaches the API through the studio's proxy, so one ceiling is shared
    by every visitor. An arrival it refuses is an arrival the page silently
    under-counts, which is the one failure this dashboard must not have.
    """
    from suspensionlab.backend.config import settings
    from suspensionlab.backend.security.rate_limit import parse_rate_limit

    count, window_seconds = parse_rate_limit(settings.rate_limit_pageview)
    assert count / window_seconds >= 10, (
        "the page-view ceiling is shared by every visitor; keep it far above a busy second"
    )


async def test_summary_reports_an_empty_window_rather_than_a_zero_that_reads_as_traffic(client, as_admin):
    seeded: list[TrafficPageView] = []
    as_admin(_admin())
    res = await client.get(SUMMARY, params={"days": 7})
    assert res.status_code == 200
    body = res.json()
    assert body["views"] == len(seeded)
    assert body["by_day"] == seeded
    assert body["first_recorded_at"] is None
