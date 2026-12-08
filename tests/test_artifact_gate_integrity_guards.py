"""The clean-clone artifact gate must never silence an integrity guard.

A guard whose whole purpose is to detect a frozen file moving cannot be turned into a
skip because the manifest it compares against is absent: that absence is precisely what
it exists to report. Behavioural tests that merely need an artifact keep skipping.
"""
from __future__ import annotations

import pytest

from tests.artifacts import classify, is_integrity_guard

GUARDS = [
    "tests/test_phase3l1_integrity_reconciliation.py::test_phase3l1_protected_physics_file_hashes",
    "tests/test_phase3l2_governance_closure.py::test_1_frozen_physics_hashes_unchanged",
    "tests/test_phase3m_independent_engineering_case.py::test_1_frozen_physics_hashes_unchanged",
    "tests/test_phase3m_independent_engineering_case.py::test_20_production_physics_unchanged",
    "tests/test_phase3n_case.py::test_1_protected_physics_hashes_unchanged",
    "tests/test_phase3p_preregistration.py::test_14_production_physics_hashes_unaltered",
]

NOT_GUARDS = [
    "tests/test_fmu_cosimulation.py",
    "tests/test_phase3m_independent_engineering_case.py::test_8_real_solver_execution",
    "tests/test_phase3n_case.py::test_13_paired_block_bootstrap_uncertainty",
    "tests/test_cloud_hardening.py::test_terraform_validate",
]


@pytest.mark.parametrize("nodeid", GUARDS)
def test_integrity_guard_is_recognised(nodeid):
    assert is_integrity_guard(nodeid) is True


@pytest.mark.parametrize("nodeid", NOT_GUARDS)
def test_behavioural_test_is_not_an_integrity_guard(nodeid):
    assert is_integrity_guard(nodeid) is False


def test_absent_manifest_on_a_guard_is_not_an_artifact_skip():
    """The gate's own decision: an absent manifest classifies as an artifact, but a guard
    nodeid must override that so the failure is reported instead of skipped."""
    reason = "FileNotFoundError: [Errno 2] No such file or directory: 'data/phase3h_final_validity_manifest.json'"
    assert classify(reason) is not None, "an absent manifest is still an artifact for behavioural tests"
    nodeid = "tests/test_phase3l1_integrity_reconciliation.py::test_phase3l1_protected_physics_file_hashes"
    assert is_integrity_guard(nodeid) is True, "so the guard must refuse the conversion"
