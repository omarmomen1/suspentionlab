"""
tests/test_plan_defaults_fail_closed.py
=======================================
A privilege field must default to the least privilege, so that forgetting to set
it fails closed rather than granting a paid tier.

Organization.plan and Team.plan both defaulted to ENTERPRISE. Every construction
site under src/ passes a plan explicitly, so no route reached the default, but a
new code path that inserted a row without one would have produced a paying-tier
organization or team for free.

Run:  python -m pytest tests/test_plan_defaults_fail_closed.py -q
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import hash_password


@pytest.mark.asyncio
async def test_organization_created_without_a_plan_is_free():
    slug = f"default-plan-org-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as db:
        db.add(Organization(name="No Plan Org", slug=slug))
        await db.commit()
    async with SessionLocal() as db:
        org = (await db.execute(select(Organization).where(Organization.slug == slug))).scalar_one()
    assert org.plan == "FREE", f"an organization created without a plan got {org.plan!r}"


@pytest.mark.asyncio
async def test_team_created_without_a_plan_is_free():
    owner_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(User(
            id=owner_id,
            email=f"owner-{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("Str0ngPass!23"),
            name="Owner",
            plan="FREE",
            onboarding_complete=True,
        ))
        await db.commit()
        slug = f"default-plan-team-{uuid.uuid4().hex[:8]}"
        db.add(Team(name="No Plan Team", slug=slug, owner_id=owner_id))
        await db.commit()
    async with SessionLocal() as db:
        team = (await db.execute(select(Team).where(Team.slug == slug))).scalar_one()
    assert team.plan == "FREE", f"a team created without a plan got {team.plan!r}"
