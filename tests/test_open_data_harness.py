"""
Proves the open-data validation harness (scripts/validate_open_data.py) is
sound on data whose truth is known, so that when a measured dataset is dropped
in, the identification path is already trusted.

Nothing here needs an external dataset.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "validate_open_data.py"


def _load_harness():
    spec = importlib.util.spec_from_file_location("validate_open_data", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def harness():
    if not SCRIPT.exists():
        pytest.skip("scripts/validate_open_data.py not present")
    return _load_harness()


def test_identification_recovers_known_ride_frequency(harness):
    """Drive the 2-DOF model with a known road, then identify the ride peak back
    from the simulated body displacement. The bound is 5% relative."""
    err = harness.synthetic_selftest()
    assert err < 0.05, f"identified ride frequency is {err * 100:.1f}% from the model's"


def test_harness_skips_cleanly_without_data(harness, tmp_path, capsys):
    """With no dataset present the harness must report the skip, not fail or
    silently claim a pass."""
    rc = harness.main(["--refdata-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "skip" in out
    assert "suspension_dataset.mat" in out


def test_harness_selftest_exit_code(harness):
    assert harness.main(["--selftest"]) == 0
