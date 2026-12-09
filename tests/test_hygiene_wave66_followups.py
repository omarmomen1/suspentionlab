"""Hygiene follow-ups found by the auditor after #53 (one test group per item).

(a) the wave 56 frozen-file re-cert is recorded in the hash paper trail, 81 hashes untouched,
(b) audit_outbox.organization_id is a plain snapshot column in the database too (new migration),
(c) the native binding guards None static alignment values,
(d) REFRESH_REPLAY_GRACE_SECONDS tolerates whitespace and an empty value.
"""
import hashlib
import importlib
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WAVE56_OLD = "73ffe930e83bac185b86dec07ec4145f32cbcc8ac97dbcbb3fc95044bc7fc11b"


# (a) ----------------------------------------------------------------------------------------
def test_wave56_paper_trail_matches_the_wave48_format():
    prov = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())["provenance"]
    assert prov["wave56_previous_hashes"] == {"src/suspensionlab/physics/parameter_identification.py": WAVE56_OLD}
    notes = prov["wave56_calibration_notes"]
    assert "Wave 56 re-certification" in notes and "02:02" in notes
    assert "wave48_native_static_alignment_notes" in prov and "wave48_previous_hashes" in prov


def test_frozen_physics_hashes_are_clean_and_complete():
    data = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())["physics"]
    assert len(data) == 81
    bad = [p for p, h in data.items()
           if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]
    assert not bad, bad


#: The key that records master's certified hash for files whose older wave record is stale.
RECONCILIATION_KEY = "frozen_hash_reconciliation_previous_hashes"


def recorded_previous_hashes(manifest: dict, master: dict | None = None) -> dict:
    """The previous hash the guard will use for each file.

    Precedence is by what this PR wrote, not by where a key sits or what it is called. A
    provenance block that this PR added or changed wins, because that is the block the PR wrote
    for the files it moves. The reconciliation key is the fallback, consulted only for a file
    no such block names.

    That ordering matters in the failure direction: the reconciliation key is a snapshot of
    master at one commit, so every later re-certification makes it stale. Under "reconciliation
    wins by name" a stale entry overrode the block the PR had just written and turned master
    red until somebody hand-advanced the snapshot (PR #241 did exactly that to master). Under
    this order a stale entry can only be consulted when the PR stayed silent about the file,
    which the standing rule already forbids.

    Blocks are read in name order so the result never depends on the order of the JSON object.
    """
    provenance = manifest["provenance"]
    recorded: dict = {}
    for key in sorted(provenance):
        val = provenance[key]
        if key == RECONCILIATION_KEY or not key.endswith("_previous_hashes") or not isinstance(val, dict):
            continue
        if master is not None and master["provenance"].get(key) == val:
            continue  # this block is master's, not this PR's
        recorded.update(val)
    reconciliation = provenance.get(RECONCILIATION_KEY)
    if isinstance(reconciliation, dict):
        for path, previous in reconciliation.items():
            recorded.setdefault(path, previous)
    return recorded


def retired_frozen_files(current: dict) -> dict:
    """Files this manifest records as retired: absent from the set, named with the base's hash.

    The one way a frozen file may leave the certified block is a record that says so and holds
    the base's certified hash for it. A record naming a file that is still present is not a
    retirement, so it is ignored here and the ordinary hash comparison decides.
    """
    record = current["provenance"].get("retired_frozen_files") or {}
    return {p: h for p, h in record.items() if isinstance(h, str) and p not in current["physics"]}


def retirements_without_a_master_recert(current: dict, base: dict) -> set:
    """Retirements whose recorded hash is not the hash the merge base certified for that file."""
    return {p for p, h in retired_frozen_files(current).items() if base["physics"].get(p) != h}


def files_without_a_master_recert(current: dict, master: dict) -> set:
    """The wave66 rule, in one place so a test can drive it directly.

    A frozen file whose certified hash differs from master's may only differ if a provenance
    record holds master's exact hash for it, and a file that has left the set may only leave
    through a retirement record. Returns the files that break that, each named.
    """
    recorded = recorded_previous_hashes(current, master)
    retired = retired_frozen_files(current)
    changed = {p for p in master["physics"] if master["physics"][p] != current["physics"].get(p)}
    return {p for p in changed if p not in retired and recorded.get(p) != master["physics"][p]}


def master_manifest():
    """origin/master's manifest, or None when git or origin/master is not available."""
    try:
        old = subprocess.run(["git", "show", "origin/master:pre_phase4_3_hashes.json"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return None
    return json.loads(old)


def merge_base_manifest():
    """The manifest as it stood where this branch left master, plus that commit's sha.

    The comparison is against the merge base rather than master's tip because the invariant is
    about what THIS branch changed, not about where master has since moved to. On a branch
    rebased onto master the two are the same commit; on a branch that is behind master it stops
    the check from failing over changes master made after the fork.
    """
    try:
        base_sha = subprocess.run(["git", "merge-base", "HEAD", "origin/master"], cwd=ROOT,
                                  capture_output=True, text=True, check=True).stdout.strip()
        old = subprocess.run(["git", "show", f"{base_sha}:pre_phase4_3_hashes.json"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return None, None
    return base_sha, json.loads(old)


def test_physics_hash_block_identical_to_merge_base_if_git_available():
    base_sha, base = merge_base_manifest()
    if base is None:
        pytest.skip("origin/master not available")
    cur = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())
    # Nothing may leave the certified block except through a retirement record that names the
    # file and holds the merge base's own certified hash for it. With no such record the retired
    # set is empty and this is exactly the wave66 check, removed == set().
    retired = retired_frozen_files(cur)
    removed = set(base["physics"]) - set(cur["physics"])
    assert removed == set(retired), removed - set(retired)
    assert retirements_without_a_master_recert(cur, base) == set(), (
        retirements_without_a_master_recert(cur, base))
    # A certification is a decision, so it has to be written down: a file may be added to the
    # certified block only if this PR also writes a NEW provenance key naming it. There is no
    # list of blessed files; an entry nobody explained fails here, and so does one explained
    # only by a note that already existed at the merge base.
    added = set(cur["physics"]) - set(base["physics"])
    new_keys = set(cur.get("provenance", {})) - set(base.get("provenance", {}))
    new_notes = " ".join(str(cur["provenance"][k]) for k in sorted(new_keys))
    unexplained = {p for p in added if p not in new_notes and Path(p).name not in new_notes}
    assert unexplained == set(), unexplained
    # A hash may differ from the merge base only through a recorded re-cert: a provenance block
    # this PR wrote, or the reconciliation fallback, must hold the merge base's exact hash.
    assert files_without_a_master_recert(cur, base) == set()


def test_a_frozen_file_cannot_leave_the_set_without_a_retirement_record():
    base_sha, base = merge_base_manifest()
    if base is None:
        pytest.skip("origin/master not available")
    cur = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())
    already_retired = set(retired_frozen_files(cur))
    victim = sorted(base["physics"])[0]
    del cur["physics"][victim]
    cur["provenance"].pop("retired_frozen_files", None)
    # Dropping the record also strips it from this manifest's own retirements, so the victim and
    # every file already retired here show up as unexplained removals. Nothing else may.
    assert set(base["physics"]) - set(cur["physics"]) - set(retired_frozen_files(cur)) == (
        {victim} | already_retired)


def test_a_retirement_record_must_hold_masters_own_hash():
    base_sha, base = merge_base_manifest()
    if base is None:
        pytest.skip("origin/master not available")
    cur = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())
    victim = sorted(base["physics"])[0]
    del cur["physics"][victim]
    cur["provenance"]["retired_frozen_files"] = {victim: "a1" * 32}
    assert retirements_without_a_master_recert(cur, base) == {victim}


# (b) ----------------------------------------------------------------------------------------
def test_outbox_fk_migration_is_the_single_head_after_wave53():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from tests._alembic_topology import single_head
    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    # Exactly one head, linear above the floor every later migration descends from. The head
    # itself is not pinned here: alembic reports it (tests/_alembic_topology.py). What this
    # test owns is the chain this wave is responsible for.
    single_head(script)
    assert script.get_revision("e4a7c1d9b2f6").down_revision == "c9d1e2f3a4b5"
    assert script.get_revision("c9d1e2f3a4b5").down_revision == "b6c7d8e9f0a1"
    assert script.get_revision("e3f4a5b6c7d8").down_revision == "d2e3f4a5b6c7"


def test_orm_has_no_organization_fk_on_audit_ledgers():
    from suspensionlab.backend.database.models.audit import AuditLog, AuditOutbox
    for model in (AuditLog, AuditOutbox):
        fks = {fk.column.table.name for fk in model.__table__.c.organization_id.foreign_keys}
        assert "organizations" not in fks, model.__tablename__


# (c) ----------------------------------------------------------------------------------------
def test_native_binding_guards_none_static_alignment():
    src = (ROOT / "src/kinematics_cpp/bindings/pybind_module.cpp").read_text()
    for key in ("static_camber_deg", "static_toe_deg"):
        pat = rf'contains\("{key}"\)\s*&&\s*!hardpoints_dict\["{key}"\]\.is_none\(\)'
        assert re.search(pat, src), key


def test_native_accepts_none_static_alignment_when_built():
    kc = pytest.importorskip("suspensionlab.physics.kinematics_core")
    from suspensionlab.backend.api.routes.kinematics_routes import BENCHMARK_PRESETS
    from suspensionlab.physics.kinematics_facade import KinematicsBackendFactory
    hp = dict(BENCHMARK_PRESETS["gt3_touring"]["hardpoints"])
    hp["static_camber_deg"] = None
    hp["static_toe_deg"] = None
    res = KinematicsBackendFactory.create("cpp").sweep(hp, -10.0, 10.0, 5)
    assert len(res.camber_deg) == 5


# (d) ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [(" 7 ", 7), ("", 5), ("   ", 5), ("0", 0), ("99", 10), ("3", 3)])
def test_refresh_grace_env_parsing(monkeypatch, raw, expected):
    from suspensionlab.backend.api.routes import auth_routes
    monkeypatch.setenv("REFRESH_REPLAY_GRACE_SECONDS", raw)
    try:
        mod = importlib.reload(auth_routes)
        assert mod.REFRESH_REPLAY_GRACE_SECONDS == expected
    finally:
        monkeypatch.delenv("REFRESH_REPLAY_GRACE_SECONDS", raising=False)
        importlib.reload(auth_routes)
