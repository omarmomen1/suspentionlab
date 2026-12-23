"""
backend/database/models/traffic.py
==================================
First-party page-view records, read by one admin-only page.

What a row is: one page arrival in the Studio, reported by our own page to our
own API. What a row is not: a person. There is deliberately no address column,
no cookie identifier, no user-agent string, no user id and no organization id.

Three reasons, each of which is also printed on the dashboard:

1. The only address our stack can see is Render's proxy (a 10.x host), not the
   visitor. A column holding it would look like a visitor count and would not
   be one, so nothing records it.
2. There is no cookie and no persistent identifier, so a returning visitor is
   not recognised. The table counts arrivals, not people.
3. The table carries no tenant column and is never joined to an organization.
   Its only reader is the global-admin traffic page, so one customer's traffic
   can never be read from another customer's session.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Index, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from suspensionlab.backend.database.core import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TrafficPageView(Base):
    """One page arrival, as reported by the page itself."""

    __tablename__ = "traffic_page_views"
    __table_args__ = (
        Index("ix_traffic_page_views_ts", "ts"),
        Index("ix_traffic_page_views_path_ts", "path", "ts"),
        Index("ix_traffic_page_views_source_ts", "source", "ts"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: UTC instant of the arrival. Every window on the dashboard is cut from this.
    ts = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    #: Site-relative path with no query string, e.g. "/quarter-car".
    path = Column(String(512), nullable=False)
    #: The ?ref= tag we published in the link, lowercased and reduced to
    #: [a-z0-9._-]. NULL when the arrival carried no tag. This is the only
    #: "source" this table can know: no referrer header reaches us.
    source = Column(String(64), nullable=True)
    #: Host of the referring page when the browser sent one and it was not us.
    #: Host only: never the full URL, which can carry somebody's search terms.
    referrer_host = Column(String(255), nullable=True)
    #: One-way hash of a random id the page keeps in sessionStorage, salted with
    #: the UTC date. It groups the pages of one tab into one session and cannot
    #: be reversed or followed into another day. NULL when the page could not
    #: create one. Two tabs are two sessions; this is not a visitor count.
    session_hash = Column(String(64), nullable=True)
    #: True when the user agent matched a crawler/automation pattern. Kept so the
    #: dashboard can say how many arrivals it excluded instead of silently
    #: dropping them.
    is_bot = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
