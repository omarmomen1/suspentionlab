"""A tenant identifier that cannot be parsed must never mean "no filter".

``report_service`` parsed ``user_id`` / ``team_id`` with ``uuid.UUID(str(...))`` inside a
``try`` whose ``except ValueError: pass`` dropped the condition. A caller whose identifier is
not a UUID (a legacy id, an email-shaped ``sub``, a mangled token claim) therefore ran the
query with no tenant filter at all, and ``resolve_latest_or_baseline_run`` returned the most
recent run in the database, whoever it belonged to.

The filter is never dropped now. An identifier that cannot be parsed raises
``TenantScopeError`` and the request is refused.
"""

import asyncio
import uuid

import pytest

import suspensionlab.backend.services.report_service as R


def test_unparseable_user_id_is_refused():
    with pytest.raises(R.TenantScopeError):
        R._tenant_conditions(R.SimulationRun, "not-a-uuid", None)


def test_unparseable_team_id_is_refused():
    with pytest.raises(R.TenantScopeError):
        R._tenant_conditions(R.SimulationRun, None, "team-acme")


def test_valid_identifiers_still_build_the_filter():
    conditions = R._tenant_conditions(R.SimulationRun, str(uuid.uuid4()), str(uuid.uuid4()))
    assert len(conditions) == 2


def test_no_identifier_means_no_tenant_scope():
    """An internal call with neither identifier keeps the old unscoped behaviour."""
    assert R._tenant_conditions(R.SimulationRun, None, None) == []


def test_resolve_refuses_before_querying_the_database():
    """The whole point: no query runs at all when the tenant cannot be parsed."""

    class _NoQueryAllowed:
        async def execute(self, *args, **kwargs):
            raise AssertionError("database queried without a tenant filter")

    with pytest.raises(R.TenantScopeError):
        asyncio.run(R.resolve_latest_or_baseline_run(_NoQueryAllowed(), user_id="not-a-uuid"))

    with pytest.raises(R.TenantScopeError):
        asyncio.run(R.resolve_latest_or_baseline_run(_NoQueryAllowed(), user_id=None, team_id="acme-team"))
