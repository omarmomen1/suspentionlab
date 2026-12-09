"""A trial's vehicle line says what the trial includes, not a remainder it does not have.

vehicle_project_count is set to 1 at provisioning - the seeded evaluation vehicle - and never
tallies the setups the account actually holds, of which a fresh trial has three. Deriving a
"remaining" count from it told every new user, on day one, that they were at a vehicle limit
they were not at. The status now reports no remainder and says what the evaluation includes; the
refusal, if it is ever reached, offers the route instead of stating a limit.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.services.trial_service import TrialLimitExceededException, TrialService


def test_the_status_reports_no_remaining_vehicle_count():
    trial = Trial(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        status="ACTIVE",
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        simulation_run_limit=50,
        simulation_run_count=0,
        telemetry_storage_limit_bytes=52428800,
        telemetry_storage_used_bytes=0,
        vehicle_project_limit=1,
        vehicle_project_count=1,
        evaluation_title="Acme - 7-Day PRO Evaluation",
    )
    payload = trial.to_dict()

    assert payload["vehicles_remaining"] is None, (
        "a fresh trial must not report a remaining vehicle count derived from a provisioning "
        "constant; the account holds three seeded setups"
    )
    assert "seeded setup" in payload["vehicle_note"]
    assert payload["vehicle_note"]


@pytest.mark.asyncio
async def test_the_vehicle_refusal_offers_the_route_forward():
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    email = f"trialcopy-{uuid.uuid4().hex[:8]}@suspensionlab.pro"
    async with SessionLocal() as db:
        db.add(Organization(id=org_id, name="Acme", slug=f"acme-{org_id.hex[:8]}"))
        db.add(
            User(
                id=user_id,
                email=email,
                password_hash="test_pw_hash",
                organization_id=org_id,
                plan="TRIAL",
            )
        )
        db.add(
            Trial(
                id=uuid.uuid4(),
                organization_id=org_id,
                user_id=user_id,
                status="ACTIVE",
                created_at=datetime.now(timezone.utc),
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                simulation_run_limit=50,
                simulation_run_count=0,
                vehicle_project_limit=1,
                vehicle_project_count=1,
                evaluation_title="Acme - 7-Day PRO Evaluation",
            )
        )
        await db.commit()

        user = type("U", (), {"user_id": str(user_id), "organization_id": str(org_id), "plan": "TRIAL"})()
        with pytest.raises(TrialLimitExceededException) as refused:
            await TrialService.assert_trial_access(db, user, action="vehicle", delta=1)

    message = str(refused.value)
    assert "seeded setup" in message, (
        f"the refusal states a limit with no way forward: {message!r}"
    )
    assert "1/1 vehicle used" not in message
