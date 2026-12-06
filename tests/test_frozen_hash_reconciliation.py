"""Stale provenance records, and the one key that answers them.

Twelve of the 81 frozen files carry a provenance ``*_previous_hashes`` entry written by an
older wave that names a hash master no longer certifies, because later waves re-certified the
same file and never advanced the old record. Twenty-two records are affected. Every PR that
legitimately re-certifies one of those files then fails the wave66 guard, which asks for
master's current hash and finds an older one: PR #205 on ai_engineering_authority.py, PR #241
on handling_model.py.

The fix is one reconciliation key holding master's current certified hash for those twelve
files, with every wave record left exactly as it was. These tests pin that key, pin that it
holds nothing but hashes master already certifies, and drive the guard's own rule to show the
key is read rather than merely present.
"""
import json
from pathlib import Path

import pytest

from test_hygiene_wave66_followups import files_without_a_master_recert, master_physics_block

ROOT = Path(__file__).resolve().parents[1]
RECONCILIATION_KEY = "frozen_hash_reconciliation_previous_hashes"
HANDLING_MODEL = "src/suspensionlab/physics/handling_model.py"


def _manifest() -> dict:
    return json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())


def _master_physics() -> dict:
    base = master_physics_block()
    if base is None:
        pytest.skip("origin/master not available")
    return base


def _wave_records(manifest: dict) -> dict:
    """The previous hashes recorded by the individual wave entries, key left out."""
    recorded: dict = {}
    for key, val in manifest["provenance"].items():
        if key == RECONCILIATION_KEY:
            continue
        if key.endswith("_previous_hashes") and isinstance(val, dict):
            recorded.update(val)
    return recorded


def _stale(manifest: dict, base: dict) -> dict:
    """file -> (what the wave records say, what master certifies)"""
    return {p: (h, base[p]) for p, h in _wave_records(manifest).items()
            if p in base and h != base[p]}


def test_the_key_answers_every_stale_wave_record_with_masters_hash():
    cur = _manifest()
    base = _master_physics()
    stale = _stale(cur, base)
    assert stale, "the stale records are what this key exists for"
    key = cur["provenance"][RECONCILIATION_KEY]
    unanswered = {p: v for p, v in stale.items() if key.get(p) != base[p]}
    assert unanswered == {}, unanswered


def test_the_key_names_exactly_the_stale_files_and_nothing_else():
    """Recording a file that is not stale would be a record with no defect behind it."""
    cur = _manifest()
    base = _master_physics()
    key = cur["provenance"][RECONCILIATION_KEY]
    assert set(key) == set(_stale(cur, base))


def test_the_key_records_only_hashes_master_already_certifies():
    """The one thing this reconciliation must never do is bless a state master does not hold."""
    cur = _manifest()
    base = _master_physics()
    key = cur["provenance"][RECONCILIATION_KEY]
    assert {p: h for p, h in key.items() if base.get(p) != h} == {}


def test_the_wave66_guard_accepts_a_recert_of_a_file_that_was_in_the_trap():
    """Drive the guard's own rule on handling_model.py, the file PR #241 re-certifies.

    With the reconciliation key the guard is satisfied. Delete the key and the identical
    simulation reports an unrecorded re-cert, which is the failure #205 and #241 hit.
    """
    cur = _manifest()
    base = _master_physics()
    simulated = json.loads(json.dumps(cur))
    simulated["physics"][HANDLING_MODEL] = "9c12ebc8" + "0" * 56

    assert files_without_a_master_recert(simulated, base) == set()

    without_key = json.loads(json.dumps(simulated))
    del without_key["provenance"][RECONCILIATION_KEY]
    assert files_without_a_master_recert(without_key, base) == {HANDLING_MODEL}


def test_a_recert_the_key_does_not_cover_still_fails_the_guard():
    """The guard must not become a rubber stamp: an uncovered re-cert is still an unrecorded one."""
    cur = _manifest()
    base = _master_physics()
    simulated = json.loads(json.dumps(cur))
    simulated["physics"][HANDLING_MODEL] = "9c12ebc8" + "0" * 56
    del simulated["provenance"][RECONCILIATION_KEY][HANDLING_MODEL]
    assert files_without_a_master_recert(simulated, base) == {HANDLING_MODEL}
