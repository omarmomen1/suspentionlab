"""A session list that could not be read is not an empty session list.

The telemetry panel used to answer a failed session query with [] and the client rendered
"No sessions yet. Upload a CSV to inspect every channel and QA row." to an account that had
sessions, inviting an upload of data that was already there.
"""
from __future__ import annotations

import asyncio

import pytest

from suspensionlab.backend.api.routes import telemetry_routes as tr


class _User:
    user_id = "11111111-1111-1111-1111-111111111111"
    organization_id = "22222222-2222-2222-2222-222222222222"


class _BrokenDb:
    """A database that answers every query with a connection error."""

    async def execute(self, *args, **kwargs):
        raise RuntimeError("connection reset by peer")


class _EmptyDb:
    """A healthy database with no session rows."""

    async def execute(self, *args, **kwargs):
        class _Result:
            def scalars(self):
                return self

            def all(self):
                return []

        return _Result()


def test_listing_raises_instead_of_pretending_the_table_is_empty():
    with pytest.raises(tr.SessionListingUnavailable):
        asyncio.run(
            tr._list_session_records_db(_BrokenDb(), _User.organization_id, _User.user_id)
        )


def test_sessions_route_reports_a_partial_list_when_the_read_fails():
    out = asyncio.run(tr.list_telemetry_sessions(user=_User(), db=_BrokenDb()))

    assert out["complete"] is False
    assert out["unavailable"] == "stored sessions"
    assert out["warning"], "a partial list must say so in words the client can render"
    assert "incomplete" in out["warning"]


def test_sessions_route_is_complete_when_the_read_works():
    out = asyncio.run(tr.list_telemetry_sessions(user=_User(), db=_EmptyDb()))

    assert out["complete"] is True
    assert out["unavailable"] is None
    assert out["warning"] is None


def test_a_failed_query_is_never_reported_as_no_sessions():
    """The one assertion that must hold whatever the refusal mechanism is."""
    try:
        rows = asyncio.run(
            tr._list_session_records_db(_BrokenDb(), _User.organization_id, _User.user_id)
        )
    except Exception:
        return  # refused: the caller cannot mistake this for an empty account
    assert rows != [], "a failed session query was reported as an empty list"
