"""A frozen ledger that no longer matches the tree proves nothing, and says nothing about it.

docs/phase3e_frozen_phase3d_manifest.json pins the SHA-256 of 11 files that phase 3E's blind
validation claims its baseline against, including two physics modules. When the code those files
describe changes after the freeze, every number downstream of it is compared against a baseline that
no longer exists, and the only way anyone finds out is a hash comparison that nobody runs.

This test runs it. It fails on any tree where a pinned file has moved, and names every file that
moved, so the answer to "is this baseline still the baseline" is one command instead of an argument.

Re-pinning the ledger is a frozen-file change and is not made here.
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "phase3e_frozen_phase3d_manifest.json"


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Files pinned by docs/phase3e_frozen_phase3d_manifest.json no longer match the tree, "
        "including dynamic_lap_sim.py and telemetry_dataset.py; the assertion names every one that "
        "moved and how many. Re-pinning the ledger is a frozen-file change and belongs to the owner. "
        "strict=True: the day it is re-pinned this marker turns red instead of the proof quietly "
        "passing, so it cannot rot."
    ),
)
def test_frozen_phase3d_ledger_matches_the_tree():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ledger = manifest["file_integrity_ledger"]
    moved = []
    for rel, record in ledger.items():
        expected = record["sha256"] if isinstance(record, dict) else record
        path = ROOT / rel
        if not path.exists():
            moved.append(f"{rel}: missing from the tree")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            frozen_size = record.get("size_bytes") if isinstance(record, dict) else None
            moved.append(f"{rel}: frozen {expected[:12]} ({frozen_size} bytes), now {actual[:12]} ({path.stat().st_size} bytes)")
    assert not moved, (
        f"{len(moved)} of {len(ledger)} files pinned by {MANIFEST.name} (frozen {manifest['timestamp_iso']}, "
        f"git {manifest['git_commit_sha'][:8]}) no longer match the tree, so the baseline it certifies "
        "cannot be checked against the code that produces it:\n  " + "\n  ".join(moved)
    )
