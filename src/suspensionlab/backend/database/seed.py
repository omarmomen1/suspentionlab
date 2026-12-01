"""
backend/database/seed.py
Automatic database table creation and demo user seeding for development & testing.
"""
import uuid
import logging
from sqlalchemy import select
from suspensionlab.backend.database.core import engine, Base, SessionLocal
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import hash_password
from suspensionlab.shared.models import PlanTier

logger = logging.getLogger(__name__)

import os

# Environments that may ever hold demo accounts. Anything else, including an unset
# ENVIRONMENT, is treated as not-development.
_DEV_ENVS = ("DEV", "DEVELOPMENT", "TEST", "LOCAL")
_BLOCKED_ENVS = ("PROD", "PRODUCTION", "TRIAL", "STAGING")


def resolve_demo_seed_policy() -> "tuple[bool, str, str]":
    """Decide whether demo accounts may be seeded. Fails closed.

    Returns (allowed, environment, reason).

    * ENVIRONMENT=PROD/PRODUCTION/TRIAL/STAGING: raise, as before.
    * ENVIRONMENT unset: refuse unless ALLOW_DEMO_SEEDING is explicitly true. An unset
      environment used to be assumed to be development, which is how a deploy that forgot
      the variable could seed james@company.com with a built-in password.
    * ENVIRONMENT set to a development value: allowed; ALLOW_DEMO_SEEDING=false still disables it.
    """
    raw = os.getenv("ENVIRONMENT")
    env = (raw or "").strip().upper()
    if env in _BLOCKED_ENVS:
        raise RuntimeError(
            "CRITICAL: Refusing to seed default demo accounts in non-development environment."
        )
    opt_in = os.getenv("ALLOW_DEMO_SEEDING", "").strip().lower() in ("true", "1", "yes")
    if not env:
        if not opt_in:
            return False, "", (
                "ENVIRONMENT is not set. Demo seeding is refused because an unset environment is "
                "not treated as development. Set ENVIRONMENT=DEV for local work, or "
                "ALLOW_DEMO_SEEDING=true to seed a demo environment on purpose."
            )
        return True, "UNSET", "ENVIRONMENT is not set but ALLOW_DEMO_SEEDING is explicitly true."
    if not opt_in and os.getenv("ALLOW_DEMO_SEEDING") is not None:
        return False, env, "Demo user seeding skipped: ALLOW_DEMO_SEEDING is disabled."
    return True, env, ""


def demo_password(var: str, fallback: str, env: str = "") -> str:
    """Credential for a demo account.

    An explicit value always wins. The built-in fallback applies only when ENVIRONMENT is
    explicitly a development value; with ENVIRONMENT unset or set to anything else the
    caller must supply the variable, so a forgotten variable cannot create a known login.
    """
    value = os.getenv(var)
    if value:
        return value
    resolved = (env or (os.getenv("ENVIRONMENT") or "")).strip().upper()
    # "UNSET" reaches here only when ALLOW_DEMO_SEEDING was set on purpose.
    if resolved in _DEV_ENVS or resolved == "UNSET":
        return fallback
    raise RuntimeError(
        f"CRITICAL: {var} is not set and ENVIRONMENT is not explicitly a development value. "
        "Refusing to create a demo account with a built-in password."
    )


async def seed_demo_users():
    """Ensure database schema exists and seed default demo / development users."""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        logger.warning("Auto create_all encountered exception (likely already migrated): %s", e)

    allowed, env, reason = resolve_demo_seed_policy()
    if not allowed:
        logger.warning("Demo user seeding skipped: %s", reason)
        return

    from suspensionlab.backend.database.models.organization import Organization
    from suspensionlab.backend.database.models.team import Team

    async with SessionLocal() as db:
        # Ensure default enterprise organization and team exist
        org_slug = "williams-racing"
        res_org = await db.execute(select(Organization).where(Organization.slug == org_slug))
        org = res_org.scalar_one_or_none()
        if not org:
            org = Organization(
                id=uuid.uuid4(),
                name="Williams Grand Prix Engineering",
                slug=org_slug,
                plan="ENTERPRISE",
            )
            db.add(org)
            await db.flush()

        res_team = await db.execute(select(Team).where(Team.organization_id == org.id))
        team = res_team.scalar_one_or_none()
        james_id = uuid.uuid4()
        res_james_existing = await db.execute(select(User).where(User.email == "james@company.com"))
        existing_james = res_james_existing.scalar_one_or_none()
        if existing_james:
            james_id = existing_james.id

        if not team:
            if not existing_james:
                # teams.owner_id is NOT NULL and a foreign key to users.id, which Postgres enforces
                # (SQLite does not). The owner must exist first: insert the user without a team, then
                # the team; the demo-account loop below links the user to the team.
                _james_cred = demo_password("DEMO_ADMIN_PASSWORD", "admin123!", env)  # noqa: SEC007
                db.add(User(
                    id=james_id,
                    email="james@company.com",
                    password_hash=hash_password(_james_cred),
                    name="James Engineer",
                    plan=PlanTier.ENTERPRISE,
                    is_admin=True,
                    org_role="ORG_ADMIN",
                    team_role="OWNER",
                    organization_id=org.id,
                    team_id=None,
                    onboarding_complete=True,
                ))
                await db.flush()
            team = Team(
                id=uuid.uuid4(),
                name="Vehicle Dynamics",
                slug="vehicle-dynamics",
                organization_id=org.id,
                owner_id=james_id,
                plan="ENTERPRISE",
            )
            db.add(team)
            await db.flush()

        admin_cred = demo_password("DEMO_ADMIN_PASSWORD", "admin123!", env)  # noqa: SEC007
        user_cred = demo_password("DEMO_USER_PASSWORD", "demo1234", env)

        demo_accounts = [
            {
                "email": "james@company.com",
                "password": admin_cred,
                "name": "James Engineer",
                "plan": PlanTier.ENTERPRISE,
                "is_admin": True,
                "org_role": "ORG_ADMIN",
                "team_role": "OWNER",
                "organization_id": org.id,
                "team_id": team.id,
                "onboarding_complete": True,
            },
            {
                "email": "demo@suspensionlab.io",
                "password": user_cred,
                "name": "Demo Engineer",
                "plan": PlanTier.PRO,
                "is_admin": True,
                "org_role": "ORG_ADMIN",
                "team_role": "OWNER",
                "organization_id": None,
                "team_id": None,
                "onboarding_complete": True,
            },
        ]

        for acc in demo_accounts:
            res = await db.execute(select(User).where(User.email == acc["email"].lower()))
            existing = res.scalar_one_or_none()
            if not existing:
                new_user = User(
                    id=uuid.uuid4(),
                    email=acc["email"].lower(),
                    password_hash=hash_password(acc["password"]),
                    name=acc["name"],
                    plan=acc["plan"],
                    is_admin=acc["is_admin"],
                    org_role=acc["org_role"],
                    team_role=acc["team_role"],
                    organization_id=acc["organization_id"],
                    team_id=acc["team_id"],
                    onboarding_complete=acc["onboarding_complete"],
                )
                db.add(new_user)
                logger.info("Seeded demo user: %s", acc["email"])
            else:
                # Update password hash to match demo password in dev environment
                existing.password_hash = hash_password(acc["password"])
                existing.plan = acc["plan"]
                existing.is_admin = acc["is_admin"]
                existing.org_role = acc["org_role"]
                existing.team_role = acc["team_role"]
                if acc["organization_id"] and not existing.organization_id:
                    existing.organization_id = acc["organization_id"]
                if acc["team_id"] and not existing.team_id:
                    existing.team_id = acc["team_id"]
                existing.onboarding_complete = True

        await db.commit()
