"""The response must not depend on whether the address matched - in body or in time.

Measured on the deployed build before this change: a real address answered in 751 ms, a
non-existent one in 21 ms. The bodies were already identical; the clock was not. Minting the
token and attempting the send now happen in a background task, so both paths return after the
same lookup and nothing else.

The request id is passed into that task rather than read from the context there, because a
background task does not necessarily inherit the request's context and the id belongs in the
message text, not only in the log envelope.
"""
from __future__ import annotations

import inspect

import pytest

from suspensionlab.backend.api.routes import auth_routes


def test_the_send_is_not_on_the_response_path():
    src = inspect.getsource(auth_routes.forgot_password)
    assert "background.add_task" in src
    # The three things only the matched path pays for must not appear in the handler itself.
    assert "create_password_reset_token(" not in src
    assert "send_password_reset_email(" not in src


def test_the_request_id_is_passed_in_rather_than_read_in_the_task():
    src = inspect.getsource(auth_routes._deliver_password_reset)
    assert "request_id: str" in src
    assert "request_id_ctx" not in src
    # And it reaches the message text, not only the log envelope.
    assert "(request_id=%s)" in src


@pytest.mark.asyncio
async def test_a_missing_provider_key_still_logs_the_real_request_id(caplog):
    """A missing key logs the id it was given, never None."""
    import logging

    with caplog.at_level(logging.ERROR, logger=auth_routes.__name__):
        await auth_routes._deliver_password_reset("audit.handling.20261210@example.com", "user-1", "req-abc123")

    line = "\n".join(r.getMessage() for r in caplog.records)
    assert "NOT delivered" in line
    assert "req-abc123" in line
    assert "None" not in line
