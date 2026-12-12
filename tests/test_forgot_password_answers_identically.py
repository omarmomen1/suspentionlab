"""A password reset request must answer the same way for a real address and an unknown one.

The difference was a 500 for an address that has an account and a 200 for one that does not,
which is both an account-enumeration oracle and a false statement that mail was sent. The cause
was an AttributeError on a settings field that did not exist; that is fixed, and this is the
route-level assertion that keeps the two answers identical.

Run against the endpoint, not the mail helper, because the leak was in what the endpoint said.
"""
import uuid

import pytest

from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import hash_password

BODY = {"email": ""}


async def _post(client, address):
    return await client.post("/auth/forgot-password", json={"email": address})


@pytest.mark.asyncio
async def test_a_real_and_an_unknown_address_get_the_same_answer(client, db_session):
    real = f"reset-real-{uuid.uuid4().hex[:8]}@test.example"
    db_session.add(
        User(
            id=uuid.uuid4(),
            email=real,
            password_hash=hash_password("some-password-1234"),
            name="Test Account",
            plan="PRO",
            onboarding_complete=True,
        )
    )
    await db_session.commit()

    known = await _post(client, real)
    unknown = await _post(client, f"reset-unknown-{uuid.uuid4().hex[:8]}@test.example")

    assert known.status_code == 200, known.text
    assert unknown.status_code == 200, unknown.text
    assert known.json() == unknown.json(), "the two addresses can be told apart by the answer"
    # And the answer does not claim a delivery that did not happen.
    assert "sent" in known.json().get("message", "").lower()
    assert "if an account" in known.json().get("message", "").lower()


@pytest.mark.asyncio
async def test_an_unknown_address_never_reaches_a_500(client):
    resp = await _post(client, f"reset-nobody-{uuid.uuid4().hex[:8]}@test.example")
    assert resp.status_code == 200, resp.text
