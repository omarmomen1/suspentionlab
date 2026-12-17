"""A reset page must not tell an attacker which token states are real.

/auth/reset is public: anyone can open it with any token they like. If a token that was never
issued answers differently from one that expired or one that was already used, the page becomes
the account-enumeration oracle the endpoint itself stopped being. The endpoint's own answers are
pinned here, because the page cannot distinguish states the API already collapses.
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from suspensionlab.backend.security.jwt_utils import create_password_reset_token

RESET = "/api/v1/auth/reset-password"
NEW_PASSWORD = "correct-horse-battery"


@pytest.mark.asyncio
async def test_a_token_that_never_existed_and_an_expired_one_answer_identically(client):
    never_issued = await client.post(RESET, json={"token": "not.a.real.token", "new_password": NEW_PASSWORD})
    expired = await client.post(
        RESET,
        json={
            "token": create_password_reset_token("00000000-0000-0000-0000-000000000000", expires_delta=timedelta(seconds=-60)),
            "new_password": NEW_PASSWORD,
        },
    )

    assert never_issued.status_code == expired.status_code
    # Same status and the same sentence; only the per-request id differs, which is not a token fact.
    assert never_issued.json()["detail"] == expired.json()["detail"]
    assert "detail" in never_issued.json()
