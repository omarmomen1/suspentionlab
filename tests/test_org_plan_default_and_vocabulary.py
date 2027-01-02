"""organizations.plan defaults to the free tier, and refuses a value that is not a tier.

The live column read (2026-12-13, information_schema on neondb) as
`character varying(20) NOT NULL DEFAULT 'ENTERPRISE'::character varying`, with the primary key as
the table's only constraint. So the database itself handed out the top tier to any insert that did
not name a plan, and accepted any string as a tier.

These tests hold the three things that make the change real: the ORM default, the server default,
and the vocabulary constraint - each one exercised against a schema built from the model, plus the
migration's frozen copy held equal to the enum the code actually uses.
"""
from __future__ import annotations

import importlib.util
import pathlib
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic/versions/c5d6e7f8a9b0_org_plan_default_is_free.py"


def _migration():
    spec = importlib.util.spec_from_file_location("org_plan_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _plan_tiers() -> set[str]:
    from suspensionlab.shared.models import PlanTier

    return {tier.value for tier in PlanTier}


def _model_check_values() -> set[str]:
    """The values the model's own check constraint allows, read from the constraint SQL."""
    import re

    from suspensionlab.backend.database.models.organization import Organization

    for constraint in Organization.__table__.constraints:
        sqltext = getattr(constraint, "sqltext", None)
        if sqltext is not None and "plan" in str(sqltext):
            return set(re.findall(r"'([A-Z_]+)'", str(sqltext)))
    raise AssertionError(
        "organizations has no check constraint on plan; a typo in the tier column is accepted"
    )


def test_the_model_defaults_to_the_free_tier():
    from suspensionlab.backend.database.models.organization import Organization

    default = Organization.__table__.c.plan.default
    assert default is not None, "plan has no ORM default, so an insert must name it or fail"
    assert str(default.arg) == "FREE", (
        f"the ORM default for organizations.plan is {default.arg!r}; an insert that omits a plan "
        "hands out a tier nobody chose"
    )


def test_the_server_default_is_the_free_tier():
    from suspensionlab.backend.database.models.organization import Organization

    server_default = Organization.__table__.c.plan.server_default
    assert server_default is not None, (
        "plan has no server default in the model, so a raw insert that omits it fails or takes "
        "whatever the database was left with"
    )
    assert "FREE" in str(server_default.arg), server_default.arg


def test_the_model_constraint_names_every_tier_the_code_uses():
    assert _model_check_values() == _plan_tiers(), (
        "the model's plan constraint and PlanTier disagree, so the database would refuse a value "
        "the code can legitimately write, or accept one it cannot"
    )


def test_the_migration_matches_the_model_and_the_enum():
    migration = _migration()
    assert migration.SERVER_DEFAULT == "FREE"
    assert set(migration.PLAN_VOCABULARY) == _plan_tiers(), (
        "the migration's frozen vocabulary and PlanTier have drifted; a tier added to the code "
        "needs its own migration"
    )
    assert set(migration.PLAN_VOCABULARY) == _model_check_values()
    assert migration.down_revision == "b3c4d5e6f7a8", (
        "this revision must chain off the head it was written against"
    )
    assert migration.revision == "c5d6e7f8a9b0"


@pytest.mark.asyncio
async def test_an_insert_that_omits_a_plan_gets_the_free_tier(db_session):
    """The behaviour, through the ORM: no plan named, and the row is not enterprise."""
    from suspensionlab.backend.database.models.organization import Organization

    org = Organization(name="Omitted plan", slug=f"omitted-{uuid.uuid4().hex[:8]}")
    db_session.add(org)
    await db_session.commit()
    await db_session.refresh(org)
    assert org.plan == "FREE", f"an insert that named no plan stored {org.plan!r}"


@pytest.mark.asyncio
async def test_a_raw_insert_that_omits_a_plan_gets_the_free_tier(db_session):
    """The server default itself, with the ORM out of the way."""
    org_id = uuid.uuid4()
    slug = f"raw-{uuid.uuid4().hex[:8]}"
    # Every other NOT NULL column is named here so that plan is the only one left to a default.
    # They are named because the model gives them ORM defaults and no server defaults, which is
    # its own finding: the live table has server defaults for several of them and a schema built
    # from this model does not.
    await db_session.execute(
        text(
            "INSERT INTO organizations (id, name, slug, subscription_status, max_seats, max_teams,"
            " data_region, data_retention_days, telemetry_retention_days, audit_retention_days,"
            " auto_archive_enabled, allowed_auth_providers, saml_enabled, scim_enabled)"
            " VALUES (:id, :name, :slug, 'active', 50, 10, 'eu-central', 365, 90, 2555,"
            " 1, 'local,oidc,saml', 0, 0)"
        ),
        {"id": str(org_id), "name": "Raw insert", "slug": slug},
    )
    await db_session.commit()
    stored = (
        await db_session.execute(
            text("SELECT plan FROM organizations WHERE slug = :slug"), {"slug": slug}
        )
    ).scalar_one()
    assert stored == "FREE", f"a raw insert that named no plan stored {stored!r}"


@pytest.mark.asyncio
async def test_a_plan_that_is_not_a_tier_is_refused(db_session):
    from suspensionlab.backend.database.models.organization import Organization

    db_session.add(
        Organization(name="Not a tier", slug=f"bogus-{uuid.uuid4().hex[:8]}", plan="PLATINUM")
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()
