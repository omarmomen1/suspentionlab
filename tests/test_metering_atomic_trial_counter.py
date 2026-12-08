"""Metering: the trial simulation counter is incremented under a conditional UPDATE.

Two solves arriving together used to both pass the quota check on the last remaining run and both
record, because the check and the increment were separate statements over a row read-modify-write.
These tests pin the invariant that replaced it: the unit that does not fit updates no row, so a
burst can neither overshoot the limit nor lose an increment.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.trial import Trial
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.auth import UserContext
from suspensionlab.backend.services.trial_service import (
    TrialLimitExceededException,
    TrialService,
)

# uuid4 ids, never all-digit literals: SQLite gives a UUID column NUMERIC affinity, so an id whose
# hex is all digits round-trips as a number and the UUID result processor then chokes on it.
USER_ID = uuid.uuid4()
ORG_ID = uuid.uuid4()
TRIAL_ID = uuid.uuid4()


def _user() -> UserContext:
    return UserContext(
        user_id=str(USER_ID),
        organization_id=str(ORG_ID),
        plan="TRIAL",
        email="meter-probe@suspensionlab.test",
        name="Meter Probe",
        onboarding_complete=True,
    )


def _trial(limit: int = 5, count: int = 4) -> Trial:
    now = datetime.now(timezone.utc)
    return Trial(
        id=TRIAL_ID,
        user_id=USER_ID,
        organization_id=ORG_ID,
        created_at=now,
        expires_at=now + timedelta(days=5),
        status="ACTIVE",
        simulation_run_limit=limit,
        simulation_run_count=count,
        telemetry_storage_limit_bytes=50 * 1024 * 1024,
        telemetry_storage_used_bytes=0,
        vehicle_project_limit=1,
        vehicle_project_count=0,
        evaluation_title="Meter probe",
        contact_email="meter-probe@suspensionlab.test",
        metadata_json="{}",
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_the_unit_that_does_not_fit_is_refused_and_not_counted(db_engine):
    Session = async_sessionmaker(bind=db_engine, expire_on_commit=False, class_=AsyncSession)
    async with Session() as setup:
        setup.add(Organization(id=ORG_ID, name="Meter Probe Org", slug="meter-probe-org"))
        setup.add(
            User(
                id=USER_ID,
                email="meter-probe@suspensionlab.test",
                password_hash="not-a-real-hash",
                organization_id=ORG_ID,
                org_role="MEMBER",
                plan="TRIAL",
                onboarding_complete=True,
            )
        )
        await setup.flush()
        setup.add(_trial(limit=5, count=4))
        await setup.commit()

    async with Session() as session:
        trial = await TrialService.record_trial_usage_atomic(session, _user(), action="simulate", delta=1)
        assert trial is not None
        assert trial.simulation_run_count == 5

    async with Session() as session:
        with pytest.raises(TrialLimitExceededException) as raised:
            await TrialService.record_trial_usage_atomic(session, _user(), action="simulate", delta=1)
        detail = raised.value.detail
        assert detail["limit_type"] == "SIMULATION_LIMIT"
        assert detail["message"] == "Trial simulation limit reached (5/5 runs used)."

    async with Session() as session:
        count = (await session.execute(select(Trial.simulation_run_count))).scalar_one()
    assert count == 5, "a refused unit must not be counted"


@pytest.mark.asyncio
async def test_two_solves_at_once_on_the_last_run_charge_exactly_one(db_engine):
    """The race the conditional UPDATE exists for.

    On the single-connection sqlite test engine the two attempts may serialise; on the Postgres
    engine CI uses they race for real. Either way the invariant is the same and it is what is
    asserted: exactly one unit fits, the other is refused, and the counter ends at the limit.
    """
    Session = async_sessionmaker(bind=db_engine, expire_on_commit=False, class_=AsyncSession)
    async with Session() as setup:
        setup.add(Organization(id=ORG_ID, name="Meter Probe Org", slug="meter-probe-org"))
        setup.add(
            User(
                id=USER_ID,
                email="meter-probe@suspensionlab.test",
                password_hash="not-a-real-hash",
                organization_id=ORG_ID,
                org_role="MEMBER",
                plan="TRIAL",
                onboarding_complete=True,
            )
        )
        await setup.flush()
        setup.add(_trial(limit=5, count=4))
        await setup.commit()

    async def attempt() -> str:
        async with Session() as session:
            try:
                await TrialService.record_trial_usage_atomic(session, _user(), action="simulate", delta=1)
                return "charged"
            except TrialLimitExceededException:
                return "refused"

    results = await asyncio.gather(attempt(), attempt())
    assert sorted(results) == ["charged", "refused"], results

    async with Session() as session:
        count = (await session.execute(select(Trial.simulation_run_count))).scalar_one()
    assert count == 5, f"counter ended at {count}, limit is 5"


# ─── The gate: one unit per completed solve, refused before compute, refunded on failure ───

from suspensionlab.backend.api.routes.solver_gate import solver_gate  # noqa: E402


async def _seed(Session, limit: int = 5, count: int = 4):
    async with Session() as setup:
        setup.add(Organization(id=ORG_ID, name="Meter Probe Org", slug="meter-probe-org"))
        setup.add(
            User(
                id=USER_ID,
                email="meter-probe@suspensionlab.test",
                password_hash="not-a-real-hash",
                organization_id=ORG_ID,
                org_role="MEMBER",
                plan="TRIAL",
                onboarding_complete=True,
            )
        )
        await setup.flush()
        setup.add(_trial(limit=limit, count=count))
        await setup.commit()


async def _stored_count(Session) -> int:
    async with Session() as session:
        return (await session.execute(select(Trial.simulation_run_count))).scalar_one()


@pytest.mark.asyncio
async def test_one_completed_solve_charges_exactly_one_unit(db_engine):
    """The double-count guard: one request through the gate bills one run, not two.

    The route that was billed by hand in the first cut of this change carried this gate
    as well, so a single click charged twice. The gate is the only place that charges now,
    and this pins the arithmetic: one entry, one unit.
    """
    Session = async_sessionmaker(bind=db_engine, expire_on_commit=False, class_=AsyncSession)
    await _seed(Session, limit=5, count=4)

    async with Session() as session:
        gen = solver_gate(user=_user(), db=session)
        await gen.__anext__()  # enters the route: the unit is reserved
        try:
            await gen.__anext__()  # route returned: the reservation stands
        except StopAsyncIteration:
            pass

    assert await _stored_count(Session) == 5


@pytest.mark.asyncio
async def test_a_solve_that_raises_hands_the_reserved_unit_back(db_engine):
    Session = async_sessionmaker(bind=db_engine, expire_on_commit=False, class_=AsyncSession)
    await _seed(Session, limit=5, count=4)

    async with Session() as session:
        gen = solver_gate(user=_user(), db=session)
        await gen.__anext__()
        with pytest.raises(RuntimeError):
            await gen.athrow(RuntimeError("solver blew up"))

    assert await _stored_count(Session) == 4, "a failed solve must not cost a run"


@pytest.mark.asyncio
async def test_two_solves_at_once_on_the_last_run_let_exactly_one_through(db_engine):
    """The race, at the gate rather than at the counter.

    Both requests arrive with one unit left. The reservation is the admission decision, so
    one enters and the other is refused before any compute: the counter ends at the limit
    and only one of the two solves ran. Charging after the solve would let both run and both
    record, which is the bug this replaces.
    """
    Session = async_sessionmaker(bind=db_engine, expire_on_commit=False, class_=AsyncSession)
    await _seed(Session, limit=5, count=4)

    async def attempt() -> str:
        async with Session() as session:
            gen = solver_gate(user=_user(), db=session)
            try:
                await gen.__anext__()
            except TrialLimitExceededException:
                return "refused"
            try:
                await gen.__anext__()
            except StopAsyncIteration:
                pass
            return "entered"

    results = await asyncio.gather(attempt(), attempt())
    assert sorted(results) == ["entered", "refused"], results
    assert await _stored_count(Session) == 5
