"""An artifact the registry cannot produce is a guard that can never run, and four guards are pinned to one.

data/phase3h_final_validity_manifest.json is written by
src/suspensionlab/backend/services/historical_blind_case_runner.py, a service, so no script in
scripts/ produces it. scripts/ci_generate_fixtures.py --run only executes producers the registry
names, so on any machine this artifact stays absent and every guard pinned against it skips forever -
four in tests/test_phase5_5_historical_blind_case.py.

This test fails while that is true and passes when a producer exists, whichever way the repository
decides to provide one (a script, or a registry that knows service-produced artifacts).
"""
from __future__ import annotations

import pathlib

import pytest

from tests.artifacts import _producer_for

REL = "data/phase3h_final_validity_manifest.json"
ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "no script in scripts/ produces data/phase3h_final_validity_manifest.json; it is written by "
        "src/suspensionlab/backend/services/historical_blind_case_runner.py, which "
        "ci_generate_fixtures.py --run never executes. strict=True: the day a producer exists this "
        "marker turns red instead of the proof quietly passing, so it cannot rot."
    ),
)
def test_phase3h_final_validity_manifest_has_a_producer():
    producer = _producer_for(REL)
    assert producer is not None, (
        f"no script in scripts/ produces {REL}; it is written by "
        "src/suspensionlab/backend/services/historical_blind_case_runner.py, which "
        "scripts/ci_generate_fixtures.py --run never executes, so the guards pinned against it "
        "(tests/test_phase5_5_historical_blind_case.py) can only ever skip"
    )
    assert (ROOT / producer).exists()
