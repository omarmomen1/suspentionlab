"""Guard: an audit script must read earlier-phase numbers, not remember them.

Phase 3H.2 and Phase 3H.2.1 both carried the Phase 3H.1 counterfactual results
as literals and then computed deltas against them, so each report compared the
current run with a copy of an older number rather than with the older run. The
copies drift silently: nothing fails when the artifact and the literal disagree,
and the report keeps printing a confident delta.

The scan covers every script in scripts/, not only the run_phase* reports, and
it looks in three places: a dict value, a bare ``NAME = number``, and a number
embedded inside an expression such as ``float(metric - 4.4821)``, which is how a
remembered baseline hides when it is not the whole value.

The baseline in scripts/audit_expected_value_baseline.json is the set of such
literals that exist today, each with a note on what it is. This test fails when
a new one appears, so the decision to hardcode a number has to be made out loud.

Adding an entry to the baseline is the wrong fix. Read the artifact instead; the
readers in scripts/phase_artifacts.py return NOT_AVAILABLE when the artifact is
missing, which is what a report should say when it has not measured something.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BASELINE_FILE = SCRIPTS_DIR / "audit_expected_value_baseline.json"

sys.path.insert(0, str(SCRIPTS_DIR))
import phase_artifacts  # noqa: E402  (sibling audit helper, imported by path)


def _baseline():
    with open(BASELINE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)["entries"]


def _ident(entry):
    # Line numbers move whenever a file is edited above them, so they are not
    # part of a literal's identity; the count of identical literals is.
    return (entry["file"], entry["key"], entry["value"])


def test_no_new_expected_value_literals():
    """A numeric literal under a result-shaped name must already be accounted for."""
    hits = phase_artifacts.scan_expected_value_literals()
    new_ids = Counter(_ident(h) for h in hits) - Counter(_ident(e) for e in _baseline())
    new = [h for h in hits if _ident(h) in new_ids]
    assert not new, (
        "Audit scripts gained expected-value literals that are not in "
        f"{BASELINE_FILE.relative_to(PROJECT_ROOT)}:\n"
        + "\n".join(
            f"  {Path(h['file']).name}:{h['line']}  {h['key']} = {h['value']}" for h in new
        )
        + "\n\nRead the number from the artifact that produced it "
        "(see scripts/phase_artifacts.py), or, if it really is a record of an "
        "earlier run with no artifact, add it to the baseline with a note saying "
        "which run and which document it came from."
    )


def test_baseline_has_no_stale_entries():
    """Entries must be removed once the script reads the artifact, so the list shrinks."""
    hits = phase_artifacts.scan_expected_value_literals()
    stale_ids = Counter(_ident(e) for e in _baseline()) - Counter(_ident(h) for h in hits)
    stale = [e for e in _baseline() if _ident(e) in stale_ids]
    assert not stale, (
        "These baseline entries no longer match a literal in the tree; delete them:\n"
        + "\n".join(f"  {Path(e['file']).name}  {e['key']} = {e['value']}" for e in stale)
    )


def test_baseline_entries_carry_a_note():
    """Every grandfathered number says what it is, so it can be judged later."""
    missing = [
        f"{Path(e['file']).name}:{e['line']} {e['key']}"
        for e in _baseline()
        if not str(e.get("note", "")).strip()
    ]
    assert not missing, "Baseline entries without a note:\n" + "\n".join(missing)


def test_unparseable_scripts_are_known():
    """A script that cannot be parsed would silently drop out of the scan."""
    _hits, unparsed = phase_artifacts.scan_scripts()
    known = {
        # A generated template that is not valid Python 3.10 on its own.
        "scripts/test_enterprise.py",
        # Starts with a UTF-8 BOM.
        "scripts/validate_deployment_secrets.py",
    }
    assert set(unparsed) == known, (
        "The set of scripts the guard cannot parse changed. A new entry means part of "
        f"scripts/ is now unchecked: {sorted(set(unparsed) - known)}"
    )


def test_phase3h1_reader_reads_the_artifact(tmp_path):
    artifact = tmp_path / "phase3h1_counterfactuals.json"
    artifact.write_text(
        json.dumps(
            {
                "counterfactuals": {
                    "CF_A_Baseline": {
                        "vx_rmse_mps": 4.4821,
                        "exit_speed_error_mps": 7.3330,
                        "integrated_energy_error_mj": 1.475,
                    },
                    "CF_B2_MeasTorque_PhysicalRatio": {
                        "vx_rmse_mps": 2.7672,
                        "exit_speed_error_mps": 4.9446,
                        "integrated_energy_error_mj": 0.859,
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    cfs = phase_artifacts.phase3h1_counterfactuals(artifact)
    assert phase_artifacts.phase3h1_counterfactual_metric("CF_B2_MeasTorque_PhysicalRatio", "vx_rmse_mps", cfs) == pytest.approx(2.7672)
    assert phase_artifacts.phase3h1_counterfactual_metric("CF_A_Baseline", "exit_speed_error_mps", cfs) == pytest.approx(7.3330)


def test_phase3h1_reader_reports_not_available_when_the_artifact_is_missing(tmp_path):
    missing = tmp_path / "absent.json"
    cfs = phase_artifacts.phase3h1_counterfactuals(missing)
    assert cfs == {}
    assert (
        phase_artifacts.phase3h1_counterfactual_metric("CF_B2_MeasTorque_PhysicalRatio", "vx_rmse_mps", cfs)
        == phase_artifacts.NOT_AVAILABLE
    )


def test_phase3h1_reader_rejects_non_numeric_and_bool_cells(tmp_path):
    artifact = tmp_path / "phase3h1_counterfactuals.json"
    artifact.write_text(
        json.dumps(
            {
                "counterfactuals": {
                    "CF_X": {"vx_rmse_mps": "2.7672", "exit_speed_error_mps": True},
                }
            }
        ),
        encoding="utf-8",
    )
    cfs = phase_artifacts.phase3h1_counterfactuals(artifact)
    assert phase_artifacts.phase3h1_counterfactual_metric("CF_X", "vx_rmse_mps", cfs) == phase_artifacts.NOT_AVAILABLE
    assert phase_artifacts.phase3h1_counterfactual_metric("CF_X", "exit_speed_error_mps", cfs) == phase_artifacts.NOT_AVAILABLE


def test_phase3h2_baseline_block_reads_the_artifact_not_a_literal():
    """The Phase 3H.1 baseline in the 3H.2 report comes from the reader."""
    source = (SCRIPTS_DIR / "run_phase3h2_audit.py").read_text(encoding="utf-8")
    assert "phase3h1_counterfactual_metric(" in source
    for retired in ("4.4821", "3.7947", "2.7672", "7.9255", "2.3649", "2.7881"):
        assert retired not in source, (
            f"run_phase3h2_audit.py still carries the Phase 3H.1 literal {retired}"
        )
