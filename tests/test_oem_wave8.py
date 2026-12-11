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


def test_classifier_never_hides_a_behavioural_failure(tmp_path):
    """The rule, judged against a controlled root instead of whatever this runner has on disk.

    The measured-data job's producers write data/phase3g1_regime_audit.json before the tests run, so
    with the real tree as the root the classifier answered None for a message naming it and this
    test failed on a question it never meant to ask. Presence is part of the rule, so the test states
    it: the same message is unproven against an empty root and stands once the artifact is there.
    """
    from tests.artifacts import BINARY_RUNTIME, EXTERNAL_DATASET, FROZEN_JSON, judge, load_ledger

    ledger = load_ledger()

    def verdict(reason):
        found = judge(reason, root=tmp_path, ledger=ledger)
        return found[0] if found else None

    assert verdict("AssertionError: assert 3 == 4") is None
    assert verdict("KeyError: 'v1.optimize'") is None
    # The ledger declares data/phase3g1_regime_audit.json licensed_dataset - a producer exists but
    # needs the Stanford CSV - so the answer is EXTERNAL_DATASET. This line asserted FROZEN_JSON,
    # which the ledger has never said: it only looked right because, on a tree without the artifact,
    # the gate skipped the failing test instead of running it.
    assert verdict("AssertionError: phase3g1_regime_audit.json must exist") == EXTERNAL_DATASET
    # data/phase3p_results.json is declared no_producer, so the class is FROZEN_JSON.
    assert verdict("FileNotFoundError: [Errno 2] No such file or directory: 'data/phase3p_results.json'") == FROZEN_JSON
    assert verdict("FileNotFoundError: Authentic telemetry dataset not found at data/external/stanford_vw_golf_thunderhill_2023_11.csv") == EXTERNAL_DATASET
    # A message that names an artifact nobody declared unprovable is a real failure, not a skip.
    undeclared = "data/" + "some_undeclared_ledger" + ".json"
    assert verdict(f"FileNotFoundError: [Errno 2] No such file or directory: '{undeclared}'") is None
    # A bare root-level file name is not evidence of a data/ artifact, so it never downgrades a failure.
    assert verdict("AssertionError: pre_phase4_3_hashes.json must exist") is None
    # The artifact is present: the guard ran against it, so the failure stands.
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "phase3g1_regime_audit.json").write_text("{}")
    assert verdict("AssertionError: phase3g1_regime_audit.json must exist") is None
    assert verdict("RuntimeUnavailableError: FMPy execution binary not detected") == BINARY_RUNTIME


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


def test_the_plan_never_runs_a_producer_whose_dataset_is_missing():
    """The generator's decision, against the real producer list, with dataset presence as the variable.

    The old test asserted that no producer ran at all, which is only true on a clean clone and is
    false in the one job that fetches the dataset. What must hold in both states is that the plan
    matches the dataset: absent means every producer that reads it is declined, present means none
    is declined for that reason. The plan is checked without executing the chain, which the job
    that fetches the dataset already runs for real.
    """
    from scripts.ci_generate_fixtures import plan_producers
    from tests.artifacts import STANFORD_CSV, discover

    declined, refused, planned = plan_producers(discover())
    dataset_present = (ROOT / STANFORD_CSV).exists()

    def needs_dataset(script: str) -> bool:
        text = (ROOT / script).read_text(encoding="utf-8", errors="ignore")
        return "data/external" in text or "stanford_vw_golf" in text

    assert not [x for x in planned if x in refused], "a refused script was planned anyway"
    assert not [x for x in declined if x in planned], "a declined producer was also planned"
    if dataset_present:
        assert not declined, f"the dataset is present, yet these were declined for it: {declined}"
    else:
        run = [x for x in planned if needs_dataset(x)]
        assert not run, f"the dataset is absent, yet these producers were planned: {run}"
        assert [x for x in declined if needs_dataset(x)], (
            "the dataset is absent and nothing was declined for it, so the decline rule never fired"
        )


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
