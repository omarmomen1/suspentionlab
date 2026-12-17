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


def test_the_scan_reads_only_files_git_knows_about():
    """The count has to be a property of the commit, not of what is lying in the tree.

    A leftover probe test used to change the number: on this tree a stray file with three counted
    assertions moved the old filesystem walk from 1200 ungrounded to 1203, and the same commit
    then measured differently in different worktrees.
    """
    tests_dir = Path(numeric_assertions.TESTS)
    stray = tests_dir / "test_zz_stray_probe_never_committed.py"
    stray.write_text(
        "def test_x():\n    value = 2.0 * 3.0\n    assert abs(value - 6.0001) < 1e-6\n",
        encoding="utf-8",
    )
    try:
        listed = {p.name for p in numeric_assertions._test_files()}
    finally:
        stray.unlink()
    assert "test_zz_stray_probe_never_committed.py" not in listed
    # A file git tracks is listed; this test file is deliberately not asserted on, because in a
    # tree where it arrived as an uncommitted patch it is itself untracked, which is the point.
    assert "test_physics.py" in listed
