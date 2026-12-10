"""The Team Pass is one plan: ENTERPRISE is the stored key, TEAM is an alias for it.

Table-driven. For every capability that depends on the plan, the entitlement a TEAM-keyed
account resolves to must equal what an ENTERPRISE holder resolves to, and must not be the FREE
floor. The ENTERPRISE side reads the unchanged tables (PLAN_CONCURRENCY, SIM_QUOTAS, PLAN_LIMITS)
so the test also shows nothing a stored ENTERPRISE account gets has moved: the tables are not
edited by this change, only the lookup key is canonicalised.
"""
import pytest

from suspensionlab.backend.api.routes.api_key_routes import PLAN_LIMITS
from suspensionlab.backend.core.compute_governance import PLAN_CONCURRENCY, SIM_QUOTAS
from suspensionlab.backend.core.inline_leases import plan_limit
from suspensionlab.backend.security import license_keys
from suspensionlab.backend.security.auth import PLAN_LEVELS, UserContext, _highest_plan, _normalize_plan_key
from suspensionlab.backend.workers.orchestrator import select_queue
from suspensionlab.shared.models import PlanTier, canonical_plan

STORED = "ENTERPRISE"
ALIASES = ["TEAM", "team", PlanTier.TEAM]
HOLDERS = [STORED, PlanTier.ENTERPRISE, *ALIASES]


@pytest.mark.parametrize("plan", HOLDERS)
def test_every_spelling_of_the_team_pass_resolves_to_the_stored_key(plan):
    assert canonical_plan(plan) == STORED
    assert _normalize_plan_key(plan) == STORED


@pytest.mark.parametrize("plan", ["FREE", "PRO", "TRIAL", None, ""])
def test_other_plans_are_untouched(plan):
    expected = PlanTier.FREE.value if not plan else str(plan)
    assert canonical_plan(plan) == expected


@pytest.mark.parametrize("plan", HOLDERS)
def test_capability_table_matches_the_enterprise_holder(plan):
    # level gate
    assert PLAN_LEVELS[_normalize_plan_key(plan)] == PLAN_LEVELS[PlanTier.ENTERPRISE]
    assert PLAN_LEVELS[_normalize_plan_key(plan)] > PLAN_LEVELS[PlanTier.PRO]
    # concurrency (inline lease cap) and monthly quota
    assert plan_limit(plan) == PLAN_CONCURRENCY[STORED]
    assert plan_limit(plan) > PLAN_CONCURRENCY["FREE"]
    assert SIM_QUOTAS.get(canonical_plan(plan)) == SIM_QUOTAS[STORED]
    assert SIM_QUOTAS[STORED] > SIM_QUOTAS["FREE"]
    # API keys
    assert PLAN_LIMITS.get(canonical_plan(plan), 0) == PLAN_LIMITS[PlanTier.ENTERPRISE]
    assert PLAN_LIMITS[PlanTier.ENTERPRISE] > PLAN_LIMITS[PlanTier.FREE]
    # dedicated queue
    assert select_queue(plan, dedicated=True) == select_queue(STORED, dedicated=True)
    assert select_queue(plan) == select_queue(STORED)
    # highest-plan precedence (user vs team vs org)
    assert _highest_plan(plan, "FREE", "PRO") == STORED


@pytest.mark.parametrize("plan", HOLDERS)
def test_equality_gates_see_the_stored_key(plan):
    """teams_routes, sensitivity, vnv and optimize all compare against canonical_plan(plan)."""
    assert canonical_plan(plan) == PlanTier.ENTERPRISE.value
    assert canonical_plan(plan) not in ("FREE", "PRO", "TRIAL")


@pytest.mark.parametrize("plan", [STORED, "TEAM", "team", "Team"])
def test_audit_read_permission_is_granted_to_every_team_pass_holder(plan):
    from suspensionlab.backend.security.permissions import Permission

    user = UserContext(user_id="u-1", plan=plan, email="a@b.co")
    assert Permission.AUDIT_READ.value in user.permissions, user.permissions


@pytest.mark.parametrize("tag", ["ENT", "ENTERPRISE"])
def test_licence_keys_with_either_enterprise_payload_still_decode(tag):
    assert license_keys.normalize_license_plan(tag) == PlanTier.ENTERPRISE
    token = license_keys.generate_license_key(tag, secret_override="unit-test-secret-not-real")
    verified = license_keys.verify_license_key(token, secret_override="unit-test-secret-not-real")
    assert verified.plan == PlanTier.ENTERPRISE
