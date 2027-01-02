"""A FREE account with no trial record must not run the trial solver for free.

Measured on the local stack Dec 8 before this fix: a FREE account (no trial row)
got 200 COMPLETED from POST /api/v1/trials/simulate with quota.runs_used null,
200 from /trials/experiment and 200 from /trials/optimize, because
TrialService.assert_trial_access returned None for any plan that was not TRIAL.
"""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password
from suspensionlab.backend.services.trial_service import (
    TrialLimitExceededException,
    TrialService,
)

PW = "Password123!"


def _auth(user: User) -> dict:
    token = create_access_token({"sub": str(user.id), "email": user.email, "plan": user.plan})
    return {"Authorization": f"Bearer {token}"}


async def _seed(db: AsyncSession, plan: str) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{plan.lower()}-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password(PW),
        name=plan.title(),
        plan=plan,
        onboarding_complete=True,
    )
    db.add(user)
    await db.commit()
    return user


@pytest.mark.asyncio
async def test_free_account_is_refused_on_every_trial_solver_route(client: AsyncClient, db_session: AsyncSession):
    user = await _seed(db_session, "FREE")
    h = _auth(user)

    sim = await client.post("/api/v1/trials/simulate", json={"params": {}}, headers=h)
    assert sim.status_code == 403, sim.text
    detail = sim.json()["detail"]
    assert detail["error"] == "TRIAL_LIMIT_EXCEEDED"
    assert detail["limit_type"] == "NO_TRIAL_OR_LICENSE"
    assert "no evaluation trial" in detail["message"].lower()

    exp = await client.post(
        "/api/v1/trials/experiment",
        json={"question": "Does front roll stiffness change balance?", "hypothesis": "stiffer front"},
        headers=h,
    )
    assert exp.status_code == 403, exp.text
    assert exp.json()["detail"]["limit_type"] == "NO_TRIAL_OR_LICENSE"

    opt = await client.post("/api/v1/trials/optimize", json={}, headers=h)
    assert opt.status_code == 403, opt.text
    assert opt.json()["detail"]["limit_type"] == "NO_TRIAL_OR_LICENSE"


@pytest.mark.asyncio
async def test_paid_account_with_no_trial_is_unaffected(client: AsyncClient, db_session: AsyncSession):
    user = await _seed(db_session, "PRO")
    r = await client.post("/api/v1/trials/simulate", json={"params": {}}, headers=_auth(user))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "COMPLETED"
    # No trial row means no trial budget: the paid account is not charged a trial run.
    assert body["quota"]["runs_used"] is None


@pytest.mark.asyncio
async def test_trial_account_still_runs_and_is_charged(client: AsyncClient):
    # The trial account is provisioned by the trial onboarding path itself, so this
    # test does not depend on the signup wiring.
    reg = await client.post(
        "/api/v1/trials/register",
        json={"email": "trial-run@test.com", "password": PW, "name": "Trial Run"},
    )
    assert reg.status_code == 201, reg.text
    h = {"Authorization": f"Bearer {reg.json()['token']}"}
    before = (await client.get("/api/v1/trials/status", headers=h)).json()["simulation_run_count"]
    r = await client.post("/api/v1/trials/simulate", json={"params": {}}, headers=h)
    assert r.status_code == 200, r.text
    after = (await client.get("/api/v1/trials/status", headers=h)).json()["simulation_run_count"]
    assert after == before + 1


@pytest.mark.asyncio
async def test_free_tier_actions_are_unchanged_for_a_free_account(db_session: AsyncSession):
    """Only the metered solver action changes. Vehicle / decision / telemetry checks
    are trial limits, not licences the free tier lacks, so they still no-op."""
    user = await _seed(db_session, "FREE")

    class _Ctx:
        user_id = str(user.id)
        organization_id = None
        plan = "FREE"

    assert await TrialService.assert_trial_access(db_session, _Ctx(), action="vehicle") is None
    assert await TrialService.assert_trial_access(db_session, _Ctx(), action="decision") is None
    assert await TrialService.assert_trial_access(db_session, _Ctx(), action="telemetry_upload") is None

    # The default stays a no-op so routes with their own plan gate keep their own
    # refusal message; only the trial routes ask for the stricter check.
    assert await TrialService.assert_trial_access(db_session, _Ctx(), action="simulate") is None

    with pytest.raises(TrialLimitExceededException) as exc:
        await TrialService.assert_trial_access(
            db_session, _Ctx(), action="simulate", free_requires_trial=True
        )
    assert exc.value.detail["limit_type"] == "NO_TRIAL_OR_LICENSE"
