"""A flat aligning-moment channel must not score a perfect tyre fit.

The defect: `TireModelFitter.analyze_residuals` computed the Mz R^2 as

    r2_mz = max(0.0, 1.0 - sum(e_mz**2) / max(ss_tot_mz, 1e-6)) if ss_tot_mz > 1e-3 else 1.0

so a dataset whose Mz channel has no variance - where R^2 is undefined - was scored 1.0, a
perfect fit. That value went into `avg_r2 = mean([r2_fx, r2_fy, r2_mz])` and then into
`confidence_score`, so the one input that could not be scored was the one that lifted the
score toward its ceiling.

It is now absent: r2_Mz is None with a stated reason, and the confidence score is withheld
rather than imputed, because the mean of a missing value is not the mean of a perfect one.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.physics.tire_fitting import TireDataset, TireModelFitter


def _dataset_with_flat_mz(n: int = 400) -> TireDataset:
    """Synthetic tyre data with real Fx/Fy variation and an Mz channel that never moves."""
    ds = TireDataset.generate_synthetic(coeffs=TireCoeffs(pDx1=1.15, pDy1=1.10, pKx1=24.0, pKy1=16.0),
                                        n_samples=n, noise_std=5.0, seed=7)
    ds.Mz = np.zeros_like(ds.Mz)
    return ds


def test_a_flat_mz_channel_is_not_scored_as_a_perfect_fit():
    residuals = TireModelFitter().analyze_residuals(_dataset_with_flat_mz())

    assert residuals.r2_Mz is None, "a flat Mz channel has no R^2; it must not be reported as 1.0"
    assert residuals.r2_Mz_absent_reason, "the absence must carry a reason"
    assert "no variance" in residuals.r2_Mz_absent_reason


def test_the_confidence_score_is_withheld_when_a_component_is_absent():
    residuals = TireModelFitter().analyze_residuals(_dataset_with_flat_mz())

    assert residuals.confidence_score is None, "a mean over a missing component is not a confidence score"


def test_the_payload_carries_the_absence_rather_than_a_number():
    payload = TireModelFitter().analyze_residuals(_dataset_with_flat_mz()).to_dict()

    assert payload["R2_Score"]["Mz"] is None
    assert payload["confidence_score"] is None
    assert payload["R2_absent_reason"]


def test_a_scored_dataset_still_gets_its_numbers():
    """The guard must not swallow the normal path: real Mz variation still yields R^2 and a score."""
    ds = TireDataset.generate_synthetic(coeffs=TireCoeffs(pDx1=1.15, pDy1=1.10, pKx1=24.0, pKy1=16.0),
                                        n_samples=400, noise_std=5.0, seed=7)
    residuals = TireModelFitter().analyze_residuals(ds)

    assert residuals.r2_Mz is not None
    assert residuals.r2_Mz_absent_reason is None
    assert residuals.confidence_score is not None
    expected = float(np.mean([residuals.r2_Fx, residuals.r2_Fy, residuals.r2_Mz]))
    assert residuals.confidence_score == pytest.approx(
        float(np.clip(expected * (1.0 - min(0.3, residuals.rmse_Fy / 200.0)), 0.1, 0.99)), abs=1e-12
    )
