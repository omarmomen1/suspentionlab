"""A quota lookup must take the plan tier as the enum member or as its plain string.

``PlanTier`` is a ``(str, Enum)`` mixin, so ``str(PlanTier.PRO)`` is ``"PlanTier.PRO"``, not
``"PRO"``. A lookup written as ``SIM_QUOTAS.get(str(plan), SIM_QUOTAS["FREE"])`` therefore misses
the table whenever a caller passes the member, and answers the free allowance: a PRO account
capped at 50 solves instead of 500, with no error, no log line and no exception raised anywhere.
A paying customer quietly capped at a tenth of what they bought.

The call sites pass the column value today, which is a plain string, so nothing is firing. That
is the reason to close it now rather than later: the parameter is typed to allow either, so the
next person to touch the file will pass the enum and nothing will tell them.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from suspensionlab.backend.core import compute_governance as cg
from suspensionlab.shared.models import PlanTier

MODULE = Path(cg.__file__)


@pytest.mark.parametrize(
    "tier, expected",
    [(PlanTier.PRO, 500), (PlanTier.ENTERPRISE, 5000)],
)
def test_the_enum_member_and_its_string_resolve_to_the_same_quota(tier, expected):
    """Both forms name the same tier, so both must read the same row of the table."""
    assert cg.monthly_quota(tier) == cg.monthly_quota(tier.value)
    assert cg.monthly_quota(tier) == expected


def test_an_unknown_plan_still_falls_back_to_the_free_allowance():
    """The fallback is correct and the fix must not remove it."""
    assert cg.monthly_quota("NOT_A_PLAN") == 50
    assert cg.monthly_quota(None) == 50
    assert cg.monthly_quota("") == 50


def test_every_quota_lookup_normalises_the_plan_before_it_reads_the_table():
    """A lookup that keys on ``str(plan)`` reintroduces the defect at that call site."""
    text = MODULE.read_text(encoding="utf-8")
    # Code only: a docstring may quote the old shape as an example, and prose is not a call site.
    raw = [
        line.strip()
        for line in text.splitlines()
        if re.search(r"SIM_QUOTAS\.get\(\s*str\(", line) and "``" not in line
    ]
    assert not raw, (
        "a quota lookup keys the table on str(plan), which is 'PlanTier.PRO' for an enum member "
        "and therefore misses the table and takes the free allowance:\n  " + "\n  ".join(raw)
    )
