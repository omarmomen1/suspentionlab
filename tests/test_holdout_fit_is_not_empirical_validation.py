"""A held-out fit is correlation, not empirical validation.

physics/validity.py defines EMPIRICALLY_VALIDATED as "verified directly against authentic physical
sensor measurements", and physics/confidence_banner.py:38 narrows it to a result meeting all seven
scientific criteria. Neither is established by reproducing held-out samples of the same recording,
which is what the holdout R-squared measures - and frontend/lib/v2/status.ts renders that status
as VERIFIED, so a fit statistic was reaching the client as a verification claim.

The rule lives in one function now, so it can be tested without driving the optimizer to a
particular identifiability state: the empirical path reports CORRELATED whatever the fit, the
non-empirical path is unchanged, and the number itself stays in data_provenance with a flag for
whether it cleared the threshold.
"""
from __future__ import annotations

import pytest

from suspensionlab.physics.parameter_identification import holdout_validity_status
from suspensionlab.physics.validity import PhysicsValidityStatus


@pytest.mark.parametrize("holdout_r2", [0.0, 0.42, 0.69, 0.70, 0.88, 0.99, 1.0])
def test_empirical_telemetry_never_reports_empirical_validation(holdout_r2):
    status = holdout_validity_status(holdout_r2, is_empirical_telemetry=True)

    assert status == PhysicsValidityStatus.CORRELATED, (
        f"a held-out fit of {holdout_r2} on empirical telemetry reports {status!r}; the word that "
        "reaches the client as VERIFIED must not come from a fit statistic"
    )
    assert status != PhysicsValidityStatus.EMPIRICALLY_VALIDATED


def test_the_non_empirical_path_is_unchanged():
    assert holdout_validity_status(0.85, is_empirical_telemetry=False) == PhysicsValidityStatus.MODEL_SUPPORTED
    assert holdout_validity_status(0.70, is_empirical_telemetry=False) == PhysicsValidityStatus.MODEL_SUPPORTED
    assert holdout_validity_status(0.69, is_empirical_telemetry=False) == PhysicsValidityStatus.SIMULATION_ESTIMATE


def test_correlated_is_the_weaker_label_the_vocabulary_defines():
    """CORRELATED is a WARNING to the client, not a VERIFIED: the vocabulary says so."""
    from suspensionlab.physics.validity import _STATUS_DEGRADATION_TIER

    assert (
        _STATUS_DEGRADATION_TIER[PhysicsValidityStatus.CORRELATED]
        > _STATUS_DEGRADATION_TIER[PhysicsValidityStatus.EMPIRICALLY_VALIDATED]
    ), "CORRELATED must rank as more degraded than EMPIRICALLY_VALIDATED, or the relabel means nothing"
