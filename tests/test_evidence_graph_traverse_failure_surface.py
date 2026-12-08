"""
tests/test_evidence_graph_traverse_failure_surface.py
=====================================================
Pins the boundary between "this graph is empty" and "this graph could not be read"
on GET /api/v1/evidence-graph/traverse and /subgraph.

Why this file exists
--------------------
``traverse_endpoint`` used to carry a catch-all:

    except Exception as exc:
        logger.exception("EvidenceGraph traversal failed unexpectedly: %s", exc)
        return TraversalResponse(root=..., nodes=[], edges=[], ...)

so a database or code failure inside the traversal came back as **200 with zero
nodes**. The Evidence Graph page renders that as "No Evidence Relationships
Recorded - No authoritative relationships originate from or target <type>:<id>",
which is a factual claim, and on a failed query it is false. On 2026-12-08 the
production log showed exactly this shape twice (``operator does not exist:
integer = character varying`` raised while resolving a traversal root), so a user
asking what depended on an object was told "nothing" instead of being told the
read failed.

The application already answers an unhandled exception with a shaped
``application/problem+json`` 500 that carries a ``request_id`` and no internals
(``api/exceptions.py``, registered as the ServerErrorMiddleware handler), and
``EvidenceGraph.tsx`` already draws that as a Graph Service Error with a retry.
The catch-all prevented no leak; it only converted a failure into a false answer.

The deliberate behaviours around it are unchanged and are pinned here too: a
missing or cross-tenant root is a 404 with no existence leak, and the reserved
placeholder root ``RUN-BASELINE`` on a caller whose graph is empty is the one
200-with-empty-graph case, because a fresh account's cockpit asks for a root that
does not exist yet.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from suspensionlab.backend.api.exceptions import register_exception_handlers
from suspensionlab.backend.api.routes import evidence_graph_routes as egr
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.backend.services.evidence_graph_service import EntityNotFoundError


def _make_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(egr.router, prefix="/api/v1")

    async def _fake_db():
        yield None

    user = SimpleNamespace(user_id="00000000-0000-0000-0000-000000000001", team_id=None, organization_id=None, plan="PRO")
    app.dependency_overrides[verify_api_key] = lambda: user
    app.dependency_overrides[get_db_dependency] = _fake_db
    return app


@pytest.fixture
def failing_service(monkeypatch):
    """Make the traversal raise a non-domain exception, as a database failure does."""

    async def _boom(**kwargs):
        raise RuntimeError("asyncpg: operator does not exist: integer = character varying")

    monkeypatch.setattr(egr.EvidenceGraphService, "get_subgraph", staticmethod(_boom))
    return _boom


@pytest.fixture
def missing_root(monkeypatch):
    async def _not_found(**kwargs):
        raise EntityNotFoundError("root not found")

    monkeypatch.setattr(egr.EvidenceGraphService, "get_subgraph", staticmethod(_not_found))
    return _not_found


def _assert_is_a_shaped_500(r):
    assert r.status_code == 500, f"an unreadable graph must not answer 200: {r.status_code} {r.text[:200]}"
    assert r.headers["content-type"].startswith("application/problem+json"), r.headers["content-type"]
    body = r.json()
    assert body["status"] == 500
    assert body["type"].endswith("/errors/internal_error")
    # No internals reach the client; the message stays server-side.
    assert body["detail"] == "Internal server error"
    assert "operator does not exist" not in r.text
    # The request id is what ties the user's report to the traceback in the log.
    assert body["request_id"]
    # And it is emphatically not an empty traversal.
    assert "nodes" not in body and "edges" not in body


def test_traverse_unexpected_failure_is_500_not_an_empty_graph(failing_service):
    client = TestClient(_make_app(), raise_server_exceptions=False)
    r = client.get(
        "/api/v1/evidence-graph/traverse",
        params={"root_type": "SimulationRun", "root_id": "RUN-1844"},
    )
    _assert_is_a_shaped_500(r)


def test_subgraph_unexpected_failure_is_500_not_an_empty_graph(failing_service):
    client = TestClient(_make_app(), raise_server_exceptions=False)
    r = client.get(
        "/api/v1/evidence-graph/subgraph",
        params={"root_type": "SimulationRun", "root_id": "RUN-1844"},
    )
    _assert_is_a_shaped_500(r)


def test_traverse_missing_root_is_404_without_leaking_existence(missing_root):
    client = TestClient(_make_app(), raise_server_exceptions=False)
    r = client.get(
        "/api/v1/evidence-graph/traverse",
        params={"root_type": "SimulationRun", "root_id": "RUN-DOES-NOT-EXIST"},
    )
    assert r.status_code == 404, r.text
    assert "RUN-DOES-NOT-EXIST" not in r.text


def test_traverse_placeholder_root_on_empty_graph_still_returns_empty_200(missing_root, monkeypatch):
    """The one deliberate 200-with-empty-graph: a fresh account's cockpit asks for
    RUN-BASELINE before any run exists, and must get an empty graph, not a 404."""

    async def _empty(*args, **kwargs):
        return True

    monkeypatch.setattr(egr, "_caller_graph_is_empty", _empty)
    client = TestClient(_make_app(), raise_server_exceptions=False)
    r = client.get(
        "/api/v1/evidence-graph/traverse",
        params={"root_type": "SimulationRun", "root_id": "RUN-BASELINE"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["nodes"] == []
    assert body["edges"] == []
    assert body["traversal"]["nodes_returned"] == 0
