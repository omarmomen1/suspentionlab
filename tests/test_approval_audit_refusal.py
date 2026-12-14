"""The approval endpoint refuses in its own words when the audit row cannot be written.

The route maps AuditUnavailable to a 503 with a sentence written for the person who clicked
Approve, not for someone reading a stack trace. Before this change the same failure reached the
client as a generic 500, which told the approver nothing about whether the report had been signed.

The service is patched to raise: what is asserted here is the route's response, which is the half
that was previously wrong and the half a client actually sees. That the service raises in the
first place is covered by the unit tests on the report-generation site.
"""
from __future__ import annotations

import pytest

from suspensionlab.backend.security.audit import AuditUnavailable


@pytest.mark.asyncio
async def test_approval_refusal_is_a_503_in_its_own_words(authenticated_client):
    from suspensionlab.backend.services import report_service

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            report_service,
            "set_report_approval_status",
            _raise_audit_unavailable,
        )
        response = await authenticated_client.post(
            "/api/v1/reports/abc123/status",
            json={"status": "APPROVED", "comment": "ok"},
        )

    assert response.status_code == 503
    detail = response.json()["detail"]

    # Its own sentence, and one that says what did not happen.
    assert "This approval wasn't recorded because its audit record couldn't be written." in detail
    assert "The report is still unsigned." in detail
    assert "Try again" in detail

    # Not the generic failure the path used to return.
    assert detail != "Internal Server Error"
    assert "500" not in detail

    # The internal event code belongs in the log line, not in the response body.
    assert "REPORT_APPROVAL_SIGN_OFF" not in detail


async def _raise_audit_unavailable(*args, **kwargs):
    raise AuditUnavailable("audit table unavailable")
