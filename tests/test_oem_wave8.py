"""Wave 8: a clean clone must be green in CI, with its skips stated and counted."""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_artifact_discovery_finds_the_phase_manifests():
    from tests.artifacts import discover

    artifacts = discover()
    assert len(artifacts) >= 50, f"only {len(artifacts)} artifacts discovered"
    names = {a.path for a in artifacts}
    assert any("phase3h" in n for n in names)
    assert any(n.startswith("data/external/") for n in names)


def test_classifier_never_hides_a_behavioural_failure():
    from tests.artifacts import BINARY_RUNTIME, EXTERNAL_DATASET, FROZEN_JSON, classify

    assert classify("AssertionError: assert 3 == 4") is None
    assert classify("KeyError: 'v1.optimize'") is None
    assert classify("AssertionError: phase3g1_regime_audit.json must exist") == FROZEN_JSON
    assert classify("FileNotFoundError: [Errno 2] No such file or directory: 'data/phase3p_results.json'") == FROZEN_JSON
    assert classify("FileNotFoundError: Authentic telemetry dataset not found at data/external/stanford_vw_golf_thunderhill_2023_11.csv") == EXTERNAL_DATASET
    # A message that names an artifact nobody declared unprovable is a real failure, not a skip.
    undeclared = "data/" + "some_undeclared_ledger" + ".json"
    assert classify(f"FileNotFoundError: [Errno 2] No such file or directory: '{undeclared}'") is None
    # An artifact that is present on disk means the guard ran: the failure stands.
    assert classify("AssertionError: pre_phase4_3_hashes.json must exist") is None
    assert classify("RuntimeUnavailableError: FMPy execution binary not detected") == BINARY_RUNTIME


def test_conftest_registers_the_gate():
    conftest = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "pytest_make_collect_report" in conftest
    assert "pytest_runtest_makereport" in conftest
    assert "clean-clone artifact gate" in conftest
    assert "unproven_artifacts.json" in conftest


def test_fixture_report_runs_and_names_producers():
    result = subprocess.run(
        [sys.executable, "scripts/ci_generate_fixtures.py", "--report"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr[-400:]
    assert "declared" in result.stdout and "missing" in result.stdout


def test_artifact_doc_records_the_hybrid_decision():
    doc = (ROOT / "tests" / "ARTIFACTS.md").read_text(encoding="utf-8")
    assert "ci_generate_fixtures.py" in doc
    assert "binary" in doc.lower()


def test_every_missing_artifact_states_why_it_cannot_be_generated():
    from tests.artifacts import discover
    for a in discover():
        if a.exists:
            continue
        assert a.generatable or a.blocker, a.path


def test_run_does_not_execute_producers_that_need_the_dataset(tmp_path):
    result = subprocess.run(
        [sys.executable, "scripts/ci_generate_fixtures.py", "--run"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr[-400:]
    assert "stanford_vw_golf_thunderhill_2023_11.csv" in result.stdout
    assert "-> running" not in result.stdout or not (ROOT / "data" / "external").exists()


def test_ci_runs_the_fixture_step_before_pytest():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert ci.index("ci_generate_fixtures.py --run") < ci.index("Run pytest with coverage")


def test_freeze_scripts_refuse_without_the_dataset(tmp_path):
    if (ROOT / "data" / "external" / "stanford_vw_golf_thunderhill_2023_11.csv").exists():
        return
    for script in ("scripts/freeze_phase3d_baseline.py", "scripts/freeze_phase3e_manifest.py"):
        result = subprocess.run([sys.executable, script], cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 2, script
        assert "REFUSING" in result.stdout
    changed = subprocess.run(["git", "status", "--porcelain", "docs/"], cwd=ROOT, capture_output=True, text=True).stdout
    assert changed.strip() == "", changed
