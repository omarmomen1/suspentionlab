"""The producer a registry names must be the script that writes the artifact, not one that reads it.

`scripts/ci_generate_fixtures.py --run` executes the producer `tests/artifacts.py` picks. When that
pick is a reader, the artifact is never created, the producer chain stops on a FileNotFoundError, and
the tests that need the artifact keep skipping with no visible cause. That is what happened to the
phase 3C results JSON: `data/phase3c_validation_results.json` was mapped to
`run_phase3c1_integrity_audit.py` (reads it) instead of `run_phase3c_multimaneuver_validation.py`
(writes it), because both start with `phase3c` and the numbered sibling sorts first.
"""
from __future__ import annotations

import pathlib

from tests.artifacts import _producer_for, discover

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _source(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def test_phase3c_results_map_to_the_script_that_writes_them():
    producer = _producer_for("data/phase3c_validation_results.json")
    assert producer == "scripts/run_phase3c_multimaneuver_validation.py"
    assert "open(RESULTS_JSON_PATH, 'w'" in _source(producer)
    assert "open(PHASE3C_RESULTS_PATH, 'r'" in _source("scripts/run_phase3c1_integrity_audit.py")


def test_no_artifact_is_mapped_to_a_reader():
    assert _producer_for("data/phase3c_validation_results.json") != "scripts/run_phase3c1_integrity_audit.py"
    for path in ("data/phase3g_validation_results.json", "data/phase3h_energy_balance.json"):
        assert _producer_for(path) not in (None, "scripts/run_phase3g1_audit.py", "scripts/run_phase3h1_audit.py")


def test_every_mapped_producer_names_its_artifact():
    unnamed = [(a.path, a.producer) for a in discover() if a.producer and pathlib.Path(a.path).name not in _source(a.producer)]
    assert not unnamed, f"producer never names the artifact it is supposed to produce: {unnamed}"


def test_an_artifact_nothing_writes_has_no_producer():
    # Written by a service (src/suspensionlab/backend/services/historical_blind_case_runner.py), not by a script.
    assert _producer_for("data/phase3h_final_validity_manifest.json") is None
