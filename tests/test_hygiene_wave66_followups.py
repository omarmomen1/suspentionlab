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


def test_frozen_physics_hashes_are_clean_and_81():
    data = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())["physics"]
    assert len(data) == 81
    bad = [p for p, h in data.items()
           if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]
    assert not bad, bad


#: The key that records master's certified hash for files whose older wave record is stale.
RECONCILIATION_KEY = "frozen_hash_reconciliation_previous_hashes"


def recorded_previous_hashes(manifest: dict) -> dict:
    """Every file's recorded previous hash, merged from all provenance *_previous_hashes entries.

    The reconciliation key is applied last, by name, so the value it holds wins for the files
    it names however the provenance block is ordered. Precedence used to come from insertion
    order: the key only won because it sat after roll_dist_construction and wave5a2, and
    sorting the block alphabetically silently reverted all twelve files to their stale
    records with every test still green.
    """
    provenance = manifest["provenance"]
    recorded: dict = {}
    for key, val in provenance.items():
        if key == RECONCILIATION_KEY:
            continue
        if key.endswith("_previous_hashes") and isinstance(val, dict):
            recorded.update(val)
    reconciliation = provenance.get(RECONCILIATION_KEY)
    if isinstance(reconciliation, dict):
        recorded.update(reconciliation)
    return recorded


def files_without_a_master_recert(current: dict, master: dict) -> set:
    """The wave66 rule, in one place so a test can drive it directly.

    A frozen file whose certified hash differs from master's may only differ if some
    provenance record holds master's exact hash for it. Returns the files that break that.
    """
    recorded = recorded_previous_hashes(current)
    changed = {p for p in master if master[p] != current["physics"].get(p)}
    return {p for p in changed if recorded.get(p) != master[p]}


def master_physics_block():
    """origin/master's physics block, or None when git or origin/master is not available."""
    try:
        old = subprocess.run(["git", "show", "origin/master:pre_phase4_3_hashes.json"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return None
    return json.loads(old)["physics"]


def test_physics_hash_block_identical_to_master_if_git_available():
    base = master_physics_block()
    if base is None:
        pytest.skip("origin/master not available")
    cur = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text())
    assert set(base) == set(cur["physics"])
    # A hash may differ from master only through a recorded re-cert: provenance *_previous_hashes
    # must hold master's exact hash for that file.
    assert files_without_a_master_recert(cur, base) == set()


# (b) ----------------------------------------------------------------------------------------
def test_outbox_fk_migration_is_the_single_head_after_wave53():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    assert script.get_heads() == ["b6c7d8e9f0a1"]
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
