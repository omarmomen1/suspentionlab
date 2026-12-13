"""The empirical label is earned by evidence, not by a default.

physics/residual_analysis.py labelled a channel EMPIRICALLY_VALIDATED whenever its fit cleared the
seven-point guard - R2 >= 0.85, holdout R2 >= 0.80, n >= 100, no systematic bias, phase lag <= 50 ms
- and ``is_empirical_telemetry`` defaulted to True, so a caller that said nothing about where the
data came from got the strongest label the vocabulary has. frontend/lib/v2/status.ts renders that
label as VERIFIED.

The default is now False: a claim about the data's origin needs evidence that the data is
measured, and "nobody said it was not" is not evidence. The guard itself is untouched - this is
about which word a qualifying fit earns, not about what qualifies.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.residual_analysis import compute_residuals


def _pair(n: int = 200):
    """A channel whose simulation matches the telemetry exactly, so every guard is satisfied."""
    t = np.linspace(0.0, 2.0, n)
    signal = 0.6 * np.sin(2 * np.pi * 1.5 * t)
    telemetry = {"time": t, "lat_acc_g": signal}
    simulation = {"time": t, "lat_acc_g": signal}
    return telemetry, simulation


def _labels(report) -> dict:
    out = {}
    for name, metric in report.channels.items():
        out[name] = metric.epistemic_label
    return out


def test_a_qualifying_fit_with_no_evidence_of_measurement_is_model_supported():
    telemetry, simulation = _pair()

    report = compute_residuals(telemetry, simulation)

    labels = _labels(report)
    assert labels, "the fixture produced no channel metrics, so it proves nothing"
    assert "EMPIRICALLY_VALIDATED" not in labels.values(), (
        "a caller that said nothing about the data's origin got the strongest label: "
        f"{labels}"
    )
    assert set(labels.values()) == {"MODEL_SUPPORTED"}, labels


def test_the_callers_flag_is_enough_evidence():
    telemetry, simulation = _pair()

    report = compute_residuals(telemetry, simulation, is_empirical_telemetry=True)

    assert set(_labels(report).values()) == {"EMPIRICALLY_VALIDATED"}, _labels(report)


def test_the_telemetry_dicts_own_declaration_is_enough_evidence():
    telemetry, simulation = _pair()
    telemetry = dict(telemetry, is_empirical_telemetry=True)

    report = compute_residuals(telemetry, simulation)

    assert set(_labels(report).values()) == {"EMPIRICALLY_VALIDATED"}, _labels(report)


def test_the_guard_is_unchanged_a_poor_fit_is_not_validated_even_when_measured():
    t = np.linspace(0.0, 2.0, 200)
    telemetry = {"time": t, "lat_acc_g": 0.6 * np.sin(2 * np.pi * 1.5 * t)}
    simulation = {"time": t, "lat_acc_g": 0.6 * np.sin(2 * np.pi * 1.5 * t + 1.2)}

    report = compute_residuals(telemetry, simulation, is_empirical_telemetry=True)

    labels = _labels(report)
    assert "EMPIRICALLY_VALIDATED" not in labels.values(), (
        f"a fit that fails the guard was labelled validated because the data was measured: {labels}"
    )
