"""The delta gate's three clauses, as arithmetic.

The gate compares a branch against its own merge base so that another branch's merges cannot turn
it red, and it carries two clauses that a plain "no worse than the base" test would miss: grounded
assertions may not fall, and the documented ceiling must equal what the branch measures.
"""
import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "numeric_assertions", Path(__file__).resolve().parents[1] / "scripts" / "audit" / "numeric_assertions.py"
)
numeric_assertions = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(numeric_assertions)

delta_verdict = numeric_assertions.delta_verdict


def _counts(ungrounded, grounded):
    return {"ungrounded": ungrounded, "grounded": grounded, "buckets": {}, "per_file": {}}


def test_a_branch_that_moves_nothing_passes_when_the_ceiling_matches():
    assert delta_verdict(_counts(1711, 4138), _counts(1711, 4138), 1711) == []


def test_an_ungrounded_assertion_above_the_base_fails():
    fails = delta_verdict(_counts(1712, 4138), _counts(1711, 4138), 1712)
    assert [kind for kind, _, _ in fails] == ["ungrounded"], fails
    assert "rose by 1" in fails[0][2], fails


def test_deleting_a_grounded_assertion_to_make_room_fails_even_at_the_same_total():
    """Ungrounded stays level, grounded falls: the delta version of raising the ceiling."""
    fails = delta_verdict(_counts(1711, 4137), _counts(1711, 4138), 1711)
    assert [kind for kind, _, _ in fails] == ["grounded"], fails
    assert "fell by 1" in fails[0][2], fails


def test_a_stale_ceiling_fails_in_both_directions():
    behind = delta_verdict(_counts(1711, 4138), _counts(1711, 4138), 1712)
    assert [kind for kind, _, _ in behind] == ["ceiling"], behind
    assert "behind" in behind[0][2], behind

    ahead = delta_verdict(_counts(1711, 4138), _counts(1711, 4138), 1700)
    assert [kind for kind, _, _ in ahead] == ["ceiling"], ahead
    assert "ahead of" in ahead[0][2], ahead
