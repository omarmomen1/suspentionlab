"""The artifact gate's rule, tested without needing the artifacts it is about.

The gate may only turn a failure into a named skip when the message names an artifact that is
absent AND declared unprovable in tests/unproven_artifacts.json. Everything else stays red, and a
guard that becomes unproven without being pinned fails the run.
"""
import pathlib
import re

from tests.artifacts import EXTERNAL_DATASET, LICENSED, NO_PRODUCER, judge, load_ledger, named_paths

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Built by concatenation on purpose: a literal path in a test file would be discovered as a new
# declared artifact by tests.artifacts.discover(), which is the point of that scan.
EXT = ".json"
PRESENT = "data/" + "probe_present" + EXT
DECLARED = "data/" + "probe_declared" + EXT
OTHER = "data/" + "probe_other" + EXT
BARE = "phase" + "probe_bare" + EXT


def _ledger(artifacts: dict) -> dict:
    return {"artifacts": artifacts, "budget": {}, "unproven_guards": []}


def test_a_present_artifact_never_makes_a_failure_a_skip(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / PRESENT).write_text("{}")
    ledger = _ledger({PRESENT: LICENSED})
    assert judge(f"AssertionError: {PRESENT} must exist", root=tmp_path, ledger=ledger) is None


def test_an_undeclared_artifact_never_makes_a_failure_a_skip(tmp_path):
    ledger = _ledger({DECLARED: LICENSED})
    assert judge(f"AssertionError: {OTHER} must exist", root=tmp_path, ledger=ledger) is None


def test_a_declared_absent_artifact_is_unproven_with_its_reason(tmp_path):
    ledger = _ledger({DECLARED: LICENSED, "data/" + BARE: NO_PRODUCER})
    assert judge(f"AssertionError: {DECLARED} must exist", root=tmp_path, ledger=ledger)[1] == LICENSED
    assert judge(f"AssertionError: {BARE} must exist", root=tmp_path, ledger=ledger)[1] == NO_PRODUCER


def test_a_behavioural_failure_is_never_a_skip(tmp_path):
    ledger = _ledger({DECLARED: LICENSED})
    assert judge("AssertionError: assert 3 == 4", root=tmp_path, ledger=ledger) is None
    assert judge("KeyError: 'v1.optimize'", root=tmp_path, ledger=ledger) is None


def test_the_ledger_pins_every_declared_artifact_and_its_reason():
    from tests.artifacts import discover

    ledger = load_ledger()
    declared = ledger["artifacts"]
    # Judged as a clean clone sees it, not as this working tree does. The measured-data job fetches
    # the licensed CSV into data/external/, and on the strength of that file being present every
    # artifact that needs it looked generatable, so the ledger failed the job for pinning exactly the
    # artifacts it must pin. The ledger is a statement about the repository; a file a workflow step
    # downloads is not part of it. The runtime question - is this artifact absent, so a failure that
    # names it is unproven rather than real - still uses why_unprovable, where presence is the point.
    for a in discover():
        reason = a.why_unprovable_in_a_clean_clone
        if reason:
            assert a.path in declared, f"{a.path} is missing from tests/unproven_artifacts.json"
            assert declared[a.path] == reason
        else:
            assert a.path not in declared, f"{a.path} is listed unprovable but could be generated"


def test_the_pinned_ceiling_matches_the_number_the_doc_states():
    """The ceiling must be a number another file states, not one this ledger can derive from itself.

    309 used to live in the ledger as a field, and it was the pin's own total minus its non-licensed
    subset: my own subtraction, Dec 8, not a documented count. A test comparing it to the pin passed
    because it compared a field written by the same hand against another field written by the same
    hand. The ceiling now comes from tests/ARTIFACTS.md, and a doc that loses its number fails here
    instead of silently disabling the check.
    """
    doc = (ROOT / "tests" / "ARTIFACTS.md").read_text(encoding="utf-8")
    match = re.search(r"unproven guard ceiling:\s*(\d+)", doc)
    assert match, (
        "tests/ARTIFACTS.md has no parseable 'unproven guard ceiling: N' line. The ceiling check "
        "cannot run, so this fails rather than skipping."
    )
    documented = int(match.group(1))
    ledger = load_ledger()
    assert ledger["budget"]["unproven_guards"] == documented, (
        f"ledger ceiling {ledger['budget']['unproven_guards']} does not match the documented {documented}"
    )
    pinned = ledger["unproven_guards"]
    # The ceiling is a budget from outside the pin, so it is NOT compared to the pin's length: that
    # comparison is what made 309, and then 317, the pin's own total wearing the word ceiling. What
    # the pin must satisfy is that it stays inside the budget, and that it is a set.
    assert len(pinned) <= documented, (
        f"{len(pinned)} guards are pinned, which is over the ceiling of {documented}"
    )
    assert len(set(pinned)) == len(pinned), "the pinned set contains duplicates"
    non_licensed = ledger["budget"]["non_licensed_guards"]
    assert set(non_licensed) <= set(ledger["unproven_guards"])


def test_every_written_reason_belongs_to_a_pinned_guard():
    ledger = load_ledger()
    pinned = set(ledger["unproven_guards"])
    for nodeid in ledger.get("guard_reasons", {}):
        assert nodeid in pinned, f"{nodeid} carries a reason but is not pinned"


# The licensed dataset and the docs manifest, built by concatenation for the same reason as the
# probes above: a literal path in a test file is discovered as a declared artifact.
CSV = "data/" + "external/stanford_vw_golf_thunderhill_2023_11" + ".csv"
DOCS_MANIFEST = "phase3o_" + "preregistration_manifest" + ".json"


def test_a_bare_manifest_name_in_a_traceback_is_not_invented_as_a_data_artifact(tmp_path):
    """A `docs/` file named on its own line is not evidence of a `data/` artifact.

    `phase3o_case_service` builds its manifest path as `PROJECT_ROOT / "docs" / "phase3o_...json"`,
    so the traceback carries the bare filename with no directory in front of it. Rewriting that
    name to `data/phase3o_...json` invents an artifact nobody declared and fails the run for a file
    that never existed. The gate may not fabricate the evidence it then judges.
    """
    ledger = _ledger({CSV: LICENSED})
    reason = (
        '        manifest_path = cls.PROJECT_ROOT / "docs" / "phase3o_preregistration_manifest.json"\n'
        '>       raise FileNotFoundError(f"Dataset missing: {ds_path}")\n'
        "E       FileNotFoundError: Dataset missing: /w/suspentionlab/" + CSV
    )
    assert "data/" + DOCS_MANIFEST not in named_paths(reason, ledger["artifacts"])
    assert judge(reason, root=tmp_path, ledger=ledger) == (EXTERNAL_DATASET, LICENSED)


def test_a_bare_name_still_resolves_when_the_ledger_declares_it(tmp_path):
    """The declared-bare-name case is not lost: a pinned artifact still matches its short mention."""
    ledger = _ledger({"data/" + BARE: NO_PRODUCER})
    assert named_paths(f"AssertionError: {BARE} must exist", ledger["artifacts"]) == ["data/" + BARE]
