"""Stale provenance records, the reconciliation fallback, and which of the two the guard uses.

Eleven of the 81 frozen files carry a provenance ``*_previous_hashes`` entry written by an
older wave that names a hash master has long since moved past. Every PR that legitimately
re-certifies one of those files needs the guard to know what the file was certified at before,
and ``provenance.frozen_hash_reconciliation_previous_hashes`` answers that for the eleven.

The precedence between that key and the blocks a PR writes itself is the whole point of this
file. The key is a snapshot of master at one commit, so every later re-certification makes it
stale. If it wins by name, a stale entry overrides the block the PR just wrote: PR #241
re-certified handling_model.py, the key still said the previous hash, and master went red until
somebody hand-advanced the snapshot. The guard therefore takes the block the PR wrote first and
only falls back to the key when the PR said nothing about the file, which the standing rule
already forbids. A stale snapshot can then never poison a PR that did its paperwork.
"""
import json
import random
import subprocess
from pathlib import Path

import pytest

from test_hygiene_wave66_followups import (
    RECONCILIATION_KEY,
    files_without_a_master_recert,
    master_manifest,
    recorded_previous_hashes,
)

ROOT = Path(__file__).resolve().parents[1]
HANDLING_MODEL = "src/suspensionlab/physics/handling_model.py"

#: The eleven files the key was written for. It held twelve until ai_engineering_authority.py
#: was retired with the AI Engineer feature (see provenance.retired_frozen_files). A file
#: added to the key later would be a file
#: somebody decided to bless without the decision being visible anywhere else.
RECONCILED = {
    "src/suspensionlab/physics/dynamic_lap_sim.py",
    "src/suspensionlab/physics/full_car.py",
    "src/suspensionlab/physics/half_car.py",
    "src/suspensionlab/physics/handling_model.py",
    "src/suspensionlab/physics/kinematics.py",
    "src/suspensionlab/physics/lap_sim.py",
    "src/suspensionlab/physics/parameter_identification.py",
    "src/suspensionlab/physics/pareto_optimizer.py",
    "src/suspensionlab/physics/provenance.py",
    "src/suspensionlab/physics/quarter_car.py",
    "src/suspensionlab/physics/track_geometry.py",
}


def _manifest() -> dict:
    return json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())


def _history_available() -> bool:
    """False in a shallow checkout, where master's manifest cannot be looked up over time.

    CI checks out at depth 1, so the history search below finds nothing there and would fail a
    test whose subject is the manifest, not the checkout. Skipping is the same rule the guard
    itself follows when origin/master is not available.
    """
    out = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    return out == "false"


def _master() -> dict:
    base = master_manifest()
    if base is None:
        pytest.skip("origin/master not available")
    return base


def _recert(manifest: dict, path: str, new_hash: str) -> dict:
    """A copy with one frozen file re-certified, as a PR that changes that file would leave it."""
    out = json.loads(json.dumps(manifest))
    out["physics"][path] = new_hash
    return out


def _with_block(manifest: dict, key: str, path: str, previous: str) -> dict:
    """A copy carrying one provenance block this PR wrote itself."""
    out = json.loads(json.dumps(manifest))
    out["provenance"][key] = {path: previous}
    return out


def _master_that_has_moved_on(master: dict) -> dict:
    """A master where handling_model.py has been re-certified again since the key was written,
    so the key's entry for it is stale, exactly as happened to #241."""
    moved = json.loads(json.dumps(master))
    moved["physics"][HANDLING_MODEL] = "a1" * 32
    return moved


def _stale_key(master: dict) -> dict:
    """The same manifest with the reconciliation entry for handling_model.py left behind."""
    out = json.loads(json.dumps(master))
    out["provenance"][RECONCILIATION_KEY][HANDLING_MODEL] = "b2" * 32
    return out


# ── the precedence ───────────────────────────────────────────────────────────────────────────

def test_a_block_the_pr_wrote_beats_a_reconciliation_entry_that_has_gone_stale():
    """#241's case. The key still holds an older hash for the file; the PR recorded its own."""
    moved = _stale_key(_master_that_has_moved_on(_master()))
    pr = _with_block(_recert(moved, HANDLING_MODEL, "c3" * 32), "wheel_rate_previous_hashes",
                     HANDLING_MODEL, moved["physics"][HANDLING_MODEL])
    assert files_without_a_master_recert(pr, moved) == set()


def test_without_its_own_block_the_same_pr_cannot_be_rescued_by_the_stale_entry():
    moved = _stale_key(_master_that_has_moved_on(_master()))
    silent = _recert(moved, HANDLING_MODEL, "c3" * 32)
    assert files_without_a_master_recert(silent, moved) == {HANDLING_MODEL}


def test_a_pr_with_no_block_falls_back_to_the_reconciliation_entry():
    """The eleven files' ordinary case: the PR says nothing, the key holds master's hash.

    Master is reconstructed at the state the key was written against, so this does not depend on
    whether master has since re-certified the file - that is the case the fallback is for, and
    the test above shows it going stale is harmless to a PR that wrote its own block.
    """
    base = json.loads(json.dumps(_master()))
    base["physics"][HANDLING_MODEL] = _manifest()["provenance"][RECONCILIATION_KEY][HANDLING_MODEL]
    pr = _recert(_manifest(), HANDLING_MODEL, "d4" * 32)
    assert files_without_a_master_recert(pr, base) == set()


def test_a_pr_with_no_block_and_no_matching_fallback_fails_and_names_the_file():
    moved = _stale_key(_master_that_has_moved_on(_master()))
    silent = _recert(moved, HANDLING_MODEL, "d4" * 32)
    missing = files_without_a_master_recert(silent, moved)
    assert missing == {HANDLING_MODEL}
    assert HANDLING_MODEL in str(missing)


def test_a_pr_that_writes_a_block_with_the_wrong_hash_still_fails():
    """Its own block is what counts, so a wrong previous hash cannot hide behind the fallback."""
    master = _master()
    pr = _with_block(_recert(_manifest(), HANDLING_MODEL, "e5" * 32), "wheel_rate_previous_hashes",
                     HANDLING_MODEL, "f6" * 32)
    assert files_without_a_master_recert(pr, master) == {HANDLING_MODEL}


# ── order independence ──────────────────────────────────────────────────────────────────────

def _provenance_orders(manifest: dict, shuffles: int = 8) -> list:
    keys = list(manifest["provenance"])
    orders = [sorted(keys), list(reversed(sorted(keys)))]
    rng = random.Random(20261206)
    for _ in range(shuffles):
        order = list(keys)
        rng.shuffle(order)
        orders.append(order)
    return orders


def _reordered(manifest: dict, order: list) -> dict:
    out = json.loads(json.dumps(manifest))
    out["provenance"] = {key: manifest["provenance"][key] for key in order}
    return out


def test_the_guard_result_does_not_depend_on_the_order_of_the_provenance_block():
    master = _master()
    moved = _stale_key(_master_that_has_moved_on(master))
    scenarios = {
        "recert with its own block": _with_block(
            _recert(moved, HANDLING_MODEL, "c3" * 32), "wheel_rate_previous_hashes",
            HANDLING_MODEL, moved["physics"][HANDLING_MODEL]),
        "recert with no block": _recert(moved, HANDLING_MODEL, "c3" * 32),
        "recert of a file the key does not cover": _recert(_manifest(), "src/suspensionlab/physics/quarter_car.py", "77" * 32),
    }
    for name, scenario in scenarios.items():
        expected = files_without_a_master_recert(scenario, moved if "quarter" not in name else master)
        for order in _provenance_orders(scenario):
            got = files_without_a_master_recert(_reordered(scenario, order), moved if "quarter" not in name else master)
            assert got == expected, (name, order[:4], got, expected)


def test_the_recorded_hash_for_each_file_is_the_same_under_every_order():
    cur = _manifest()
    master = _master()
    expected = recorded_previous_hashes(cur, master)
    for order in _provenance_orders(cur):
        assert recorded_previous_hashes(_reordered(cur, order), master) == expected


# ── the key itself ──────────────────────────────────────────────────────────────────────────

def test_the_key_covers_exactly_the_eleven_files_it_was_written_for():
    assert set(_manifest()["provenance"][RECONCILIATION_KEY]) == RECONCILED


def test_every_hash_in_the_key_was_once_a_certified_hash_for_that_file():
    """The key is a snapshot, not a free pass: every value must be a hash master really held.

    A fabricated value here would bless a state master never certified, which is the one thing
    the reconciliation must never do. It is checked against git history rather than against
    master's current value, because the key is expected to fall behind as files are re-certified
    - that is what it is for.
    """
    if not _history_available():
        pytest.skip("shallow clone: master's manifest history is not available to check the key against")
    cur = _manifest()
    for path, previous in cur["provenance"][RECONCILIATION_KEY].items():
        commits = subprocess.run(
            ["git", "log", "--format=%H", "-S", previous, "origin/master", "--", "pre_phase4_3_hashes.json"],
            cwd=ROOT, capture_output=True, text=True,
        ).stdout.split()
        assert commits, f"{path}: {previous} never appeared in master's manifest"
        certified = False
        for commit in commits[:10]:
            blob = subprocess.run(["git", "show", f"{commit}:pre_phase4_3_hashes.json"],
                                  cwd=ROOT, capture_output=True, text=True, check=True).stdout
            if json.loads(blob)["physics"].get(path) == previous:
                certified = True
                break
        assert certified, f"{path}: {previous} was never certified for that file on master"
