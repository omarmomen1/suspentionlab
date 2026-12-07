"""Recorded outputs in the test suite are hash-frozen the way the physics files are.

``pre_phase4_3_hashes.json["physics"]`` covers 81 files, all under ``src/suspensionlab/physics/``.
It does not cover the tests that pin a recorded number, so those numbers could be edited with
nothing in the repo noticing. That is not hypothetical: on 2026-12-07 the ApexSim golden was
regenerated in 954ca332 for three cases whose lap time moved with the corrected lateral load
transfer. The regeneration was right, but no guard asked for a re-certification, because no guard
was watching that file. The same freedom covers the four values pinned in
``test_14dof_telemetry_channels.py``, measured on bbaa51c and asserted to 1e-9.

The ``tests`` block in the manifest closes that. It holds the recorded outputs and the tests that
pin them:

    tests/apexsim/golden/engine_defaults.json     the stored ApexSim records
    tests/apexsim/test_golden_engine_defaults.py  the test that compares a fresh run to them
    tests/test_14dof_telemetry_channels.py        the four values recorded from a June run

What that costs, stated plainly because it is the point: an edit to any of these three files now
needs the paperwork a src/ physics change needs. Put the new hash in the block, and add a
``*_previous_hashes`` provenance entry naming master's exact hash for the file, the way
``wave48_previous_hashes`` does for ``kinematics.py``. A one-line change to a pinned expectation
is a re-certification from here on, not a silent diff.

Adding a file to the block is a decision to freeze it; removing one is a decision to stop
watching it. Both belong in a PR that says which and why.
"""
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from test_hygiene_wave66_followups import recorded_previous_hashes

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "pre_phase4_3_hashes.json"

#: The recorded outputs and the tests that pin them.
FROZEN_TESTS = {
    "tests/apexsim/golden/engine_defaults.json",
    "tests/apexsim/test_golden_engine_defaults.py",
    "tests/test_14dof_telemetry_channels.py",
}


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text())


def _master_manifest():
    """origin/master's manifest, or None when git or origin/master is not available."""
    try:
        old = subprocess.run(["git", "show", "origin/master:pre_phase4_3_hashes.json"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return None
    return json.loads(old)


def test_the_block_covers_exactly_the_declared_files():
    block = _manifest()["tests"]
    assert set(block) == FROZEN_TESTS
    assert len(block) == 3


def test_every_frozen_test_file_matches_its_hash():
    block = _manifest()["tests"]
    bad = [p for p, h in block.items()
           if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]
    assert not bad, bad


def test_a_changed_frozen_test_file_needs_a_recorded_recert():
    """A frozen test file may differ from master only through a provenance record.

    Same rule the physics block follows: the hash is not free to move on its own. A PR that
    edits one of these files records master's hash under a ``*_previous_hashes`` key, which is
    what makes the change a re-certification rather than a silent rewrite.
    """
    master = _master_manifest()
    if master is None:
        pytest.skip("origin/master not available")
    master_block = master.get("tests")
    if not master_block:
        pytest.skip("master has no tests block yet; the PR that adds it is the record")
    current = _manifest()
    assert set(master_block) == FROZEN_TESTS, "the frozen test set changed outside a PR that said so"
    recorded = recorded_previous_hashes(current, master)
    changed = {p for p in master_block if master_block[p] != current["tests"].get(p)}
    missing = {p for p in changed if recorded.get(p) != master_block[p]}
    assert missing == set(), missing
