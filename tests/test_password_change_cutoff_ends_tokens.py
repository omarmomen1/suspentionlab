"""A password change must end the session it was made from, and every token issued before it.

The page promises "Every session on this account was ended, including this one". It was not true.
change-password deleted the UserSession rows and blacklisted the refresh JTIs stored on them; the
browser's access token is in no session row, so nothing touched it and it kept working until its
own expiry, up to the 24-hour access-token lifetime.

Access tokens are not stored, so there is no list of them to revoke. The cut-off is one durable
marker per user: any token issued at or before its timestamp is refused, on every worker, with no
Redis. These tests drive the real routes and then make the real authenticated call.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

import jwt
from suspensionlab.backend.database.models.revoked_token import RevokedToken
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    ALGORITHM,
    JWT_ACTIVE_KEY,
    create_access_token,
    get_jwt_keys,
    hash_password,
    user_cutoff_jti,
    verify_password,
)

CURRENT = "current-password-1234"
NEW = "replacement-password-5678"


async def _signed_in(db_session) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"cutoff-{uuid.uuid4().hex[:8]}@test.example",
        password_hash=hash_password(CURRENT),
        name="Test Account",
        plan="PRO",
        onboarding_complete=True,
    )
    db_session.add(user)
    await db_session.commit()
    token = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    return user, token


async def _place_cutoff_in_the_past(db_session, user: User) -> int:
    """Move the cut-off a minute back and return it, so both boundary tokens are already issued.

    The cut-off is stamped by the password change at "now", and a token minted one second after
    now is a second in the future, which PyJWT refuses as an immature signature - the boundary
    could not be asserted without either sleeping or moving the mark. Moving the mark keeps the
    server's rule untouched and makes the two seconds the test cares about both in the past.
    """
    row = (
        await db_session.execute(
            select(RevokedToken).where(RevokedToken.jti == user_cutoff_jti(str(user.id)))
        )
    ).scalar_one()
    row.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=60)
    await db_session.commit()
    stamped = row.revoked_at
    # A naive column value is UTC, which is how the server reads it too.
    epoch = stamped.timestamp() if stamped.tzinfo else stamped.replace(tzinfo=timezone.utc).timestamp()
    return int(epoch)


def _token_issued_at(user: User, issued_at_epoch: int) -> str:
    """An access token carrying an explicit iat, so the boundary can be asserted without a clock.

    `create_access_token` always stamps `iat` with now, which made the boundary test a race: if the
    clock ticked between the password change and the mint, the token was a second past the cut-off
    and the server correctly let it through. This mints the same claims with the second chosen by
    the test instead.

    The payload is rebuilt here rather than borrowed from `create_access_token`, so a claim added
    to that function is not covered by this test until it is added here too.
    """
    keys = get_jwt_keys()
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "plan": user.plan,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        "iat": issued_at_epoch,
        "type": "access",
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, keys[JWT_ACTIVE_KEY], algorithm=ALGORITHM, headers={"kid": JWT_ACTIVE_KEY})


@pytest.mark.asyncio
async def test_the_session_that_made_the_change_is_refused_afterwards(client, db_session):
    user, token = await _signed_in(db_session)

    # The session works before the change.
    before = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert before.status_code == 200, before.text

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text

    after = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401, (
        "the session that changed the password was still accepted: " + after.text
    )


@pytest.mark.asyncio
async def test_a_token_issued_before_the_change_is_refused_on_a_protected_route(client, db_session):
    user, old_token = await _signed_in(db_session)
    # A second device, signed in before the change.
    other_device = create_access_token(
        {"sub": str(user.id), "email": user.email, "plan": user.plan}
    )

    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert resp.status_code == 200, resp.text

    # A protected route, not just /auth/me: the cut-off lives in the shared auth dependency.
    other = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other_device}"})
    assert other.status_code == 401, (
        "a token from before the change still reached a protected route: " + other.text
    )


@pytest.mark.asyncio
async def test_a_token_issued_after_the_change_still_works(client, db_session):
    user, old_token = await _signed_in(db_session)
    resp = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert resp.status_code == 200, resp.text

    # The boundary rule, asserted at the two seconds that matter and minted with an explicit iat
    # rather than read from the clock, so the verdict depends on the boundary and not on how fast
    # the machine happened to be between the change and the mint.
    cut_off = await _place_cutoff_in_the_past(db_session, user)

    same_second = _token_issued_at(user, cut_off)
    blocked = await client.get("/auth/me", headers={"Authorization": f"Bearer {same_second}"})
    assert blocked.status_code == 401, "a token minted in the cut-off's own second was let through"

    # JWTs carry whole-second times, so the next second is the first one unambiguously after it.
    fresh = _token_issued_at(user, cut_off + 1)
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {fresh}"})
    assert me.status_code == 200, "the new session was refused by its own cut-off: " + me.text


@pytest.mark.asyncio
async def test_the_cut_off_is_one_durable_marker_that_expires_with_the_longest_token(client, db_session):
    user, token = await _signed_in(db_session)
    await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )

    from suspensionlab.backend.security.jwt_utils import user_cutoff_jti

    rows = (
        await db_session.execute(
            select(RevokedToken).where(RevokedToken.jti == user_cutoff_jti(str(user.id)))
        )
    ).scalars().all()
    assert len(rows) == 1, "the cut-off is not exactly one marker row"
    assert rows[0].revoked_at is not None
    assert rows[0].expires_at is not None

    # "With the longest token" is the claim, so it is the assertion. The longest-lived credential a
    # cut-off has to refuse is the refresh token, not the access token: sized to 24 hours the
    # marker expired while refresh tokens were still valid for days, and a pre-change refresh
    # token could mint a new access token in that window.
    from suspensionlab.backend.security.jwt_utils import REFRESH_TOKEN_EXPIRE_MINUTES

    revoked = rows[0].revoked_at
    if revoked.tzinfo is None:
        revoked = revoked.replace(tzinfo=timezone.utc)
    expires = rows[0].expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    covered_minutes = (expires - revoked).total_seconds() / 60.0
    # One minute of slack: revoked_at keeps microseconds while the column stores whole seconds.
    assert covered_minutes >= REFRESH_TOKEN_EXPIRE_MINUTES - 1, (
        "the cut-off expires before the refresh tokens it has to refuse: "
        f"{covered_minutes:.0f} minutes against {REFRESH_TOKEN_EXPIRE_MINUTES}"
    )


@pytest.mark.asyncio
async def test_a_refresh_token_issued_before_the_change_cannot_mint_a_new_session(client, db_session):
    """The hole the cut-off alone left open.

    The marker refuses access tokens issued at or before it. A refresh token minted before the
    change could still be exchanged for a brand-new access token - one issued after the marker,
    which the marker cannot refuse. The refresh path has to read the marker too.
    """
    from suspensionlab.backend.security.jwt_utils import create_refresh_token

    user, token = await _signed_in(db_session)
    stale_refresh = create_refresh_token(
        {"sub": str(user.id), "email": user.email, "plan": user.plan}
    )

    changed = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert changed.status_code == 200, changed.text

    res = await client.post("/auth/refresh", json={"refresh_token": stale_refresh})

    assert res.status_code == 401, (
        "a refresh token from before the password change minted a new session: " + res.text
    )
    assert "token" not in res.text or res.json().get("token") is None


@pytest.mark.asyncio
async def test_a_refresh_token_without_an_issue_time_is_refused_after_a_change(client, db_session):
    """Fail closed for the tokens already in the wild.

    Refresh tokens minted before this fix carry no `iat`, and their `exp` is seven days out, so an
    access-token fallback would read them as issued in the future and let them through. Missing
    `iat` is treated as issued before the cut-off.
    """
    import jwt as pyjwt

    from suspensionlab.backend.security.jwt_utils import (
        ALGORITHM,
        JWT_ACTIVE_KEY,
        create_refresh_token,
        get_jwt_keys,
    )

    user, token = await _signed_in(db_session)
    legacy_payload = pyjwt.decode(
        create_refresh_token({"sub": str(user.id), "email": user.email, "plan": user.plan}),
        options={"verify_signature": False},
    )
    legacy_payload.pop("iat", None)
    legacy_refresh = pyjwt.encode(
        legacy_payload,
        get_jwt_keys()[JWT_ACTIVE_KEY],
        algorithm=ALGORITHM,
        headers={"kid": JWT_ACTIVE_KEY},
    )

    changed = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert changed.status_code == 200, changed.text

    res = await client.post("/auth/refresh", json={"refresh_token": legacy_refresh})
    assert res.status_code == 401, (
        "a refresh token with no issue time survived a password change: " + res.text
    )


@pytest.mark.asyncio
async def test_a_failed_cut_off_write_does_not_report_success(client, db_session, monkeypatch):
    """The write is the promise.

    If the marker row cannot be written, no session is cut off. The page must not say every
    session was ended, and the password must not change on the strength of a revocation that did
    not happen. This test forces the write to fail and holds both.
    """
    user, token = await _signed_in(db_session)

    async def _write_fails(*_args, **_kwargs):
        raise RuntimeError("revoked_tokens is unavailable")

    monkeypatch.setattr(
        "suspensionlab.backend.security.jwt_utils.record_user_token_cutoff", _write_fails
    )

    # The handler imports the function inside the route, so the patched module attribute is what it
    # calls. What the caller must not get is a success answer.
    res = await client.post(
        "/auth/change-password",
        json={"current_password": CURRENT, "new_password": NEW},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code >= 500, (
        "a password change whose session cut-off was never written answered "
        f"{res.status_code}: {res.text}"
    )
    assert res.json().get("status") != "ok", "the failed revocation was reported as success"

    # And the password did not change on a revocation that never happened.
    await db_session.rollback()
    await db_session.refresh(user)
    assert verify_password(CURRENT, user.password_hash)[0], (
        "the password changed even though the session cut-off was never written"
    )
    assert verify_password(NEW, user.password_hash)[0] is False
