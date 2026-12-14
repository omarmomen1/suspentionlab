"""A governance artifact whose audit record cannot be written is not issued.

The report, the approval and the share all carry a signature, an authority key and hashes that
somebody may have to check months later. The audit row is the record that they were issued, by
whom and under which hashes. Swallowing a failed audit write hands the artifact over as if the
record existed.
"""
from __future__ import annotations

import ast
import asyncio
import logging
import pathlib

import pytest
from fastapi import HTTPException

from suspensionlab.backend.security import audit as audit_mod


GOVERNANCE_MODULES = [
    "src/suspensionlab/backend/api/routes/report_routes.py",
    "src/suspensionlab/backend/api/routes/share_routes.py",
    "src/suspensionlab/backend/services/report_service.py",
]


async def _failing_writer(db, **kwargs):
    raise RuntimeError("audit table unavailable")


def test_require_audit_event_raises_and_logs_the_site(monkeypatch, caplog):
    monkeypatch.setattr(audit_mod, "record_audit_event", _failing_writer)

    with caplog.at_level(logging.ERROR, logger="suspensionlab.backend.security.audit"):
        with pytest.raises(audit_mod.AuditUnavailable):
            asyncio.run(
                audit_mod.require_audit_event(
                    db=object(),
                    site="share_creation",
                    event_type="REPORT_SHARED",
                )
            )

    # An operator reading the logs has to be able to tell which refusal fired and why.
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "share_creation" in messages
    assert "REPORT_SHARED" in messages
    assert "audit table unavailable" in messages


def test_report_generation_refuses_with_a_sentence_the_customer_can_act_on(monkeypatch):
    from suspensionlab.backend.api.routes import report_routes

    monkeypatch.setattr(audit_mod, "record_audit_event", _failing_writer)

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(
            report_routes._audit_report_generated(
                object(), site="report_generation_iso2631", event_type="REPORT_GENERATED"
            )
        )

    detail = excinfo.value.detail
    assert excinfo.value.status_code == 503
    # Written for the person who clicked Generate, not for someone reading a stack trace.
    assert "wasn't issued" in detail
    assert "audit record couldn't be written" in detail
    assert "Try again" in detail
    # The internal event code belongs in the log line, not in the response body.
    assert "REPORT_GENERATED" not in detail


def test_governance_modules_do_not_swallow_a_failed_audit_write():
    """No audit call in these modules may sit inside a try that passes or only logs.

    The check is on the syntax tree, so a future refactor that reintroduces the swallow fails
    here rather than in production.
    """
    root = pathlib.Path(__file__).resolve().parents[1]
    offenders = []

    for rel in GOVERNANCE_MODULES:
        tree = ast.parse((root / rel).read_text())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            swallows = all(
                (len(h.body) == 1 and isinstance(h.body[0], ast.Pass))
                or (
                    len(h.body) == 1
                    and isinstance(h.body[0], ast.Expr)
                    and isinstance(h.body[0].value, ast.Call)
                )
                for h in node.handlers
            )
            if not swallows:
                continue
            names = {
                n.attr if isinstance(n, ast.Attribute) else getattr(n, "id", "")
                for n in ast.walk(node)
                if isinstance(n, (ast.Name, ast.Attribute))
            }
            if "record_audit_event" in names or "require_audit_event" in names:
                offenders.append(f"{rel}:{node.lineno}")

    assert offenders == [], (
        "these audit writes are still wrapped in a handler that passes or only logs: "
        + ", ".join(offenders)
    )
