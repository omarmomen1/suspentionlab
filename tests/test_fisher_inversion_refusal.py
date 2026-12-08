"""A Fisher matrix that cannot be inverted refuses the calibration instead of inventing one.

``physics/parameter_identification.py`` used to fall back to ``cov = 0.05**2 * I`` and
``std_error = 5% of the value`` when the regularised Fisher information matrix could not be
inverted. That is a fabricated uncertainty: it came from no measurement, it made every
parameter look identified to +/-5%, and it fed ``is_param_identifiable`` and the
``IDENTIFIABLE`` state shown next to each calibrated parameter.

The calibration now refuses with state ``CALIBRATION_FAILED``, no covariance matrix, and a
reason that says the data cannot identify these parameters.
"""

import numpy as np

import suspensionlab.physics.parameter_identification as pi
from suspensionlab.physics.parameter_identification import (
    IdentifiabilityState,
    identify_suspension_parameters,
    simulate_quarter_car_response,
)

NOMINAL = {"k_s": 25000.0, "c": 1900.0, "MR": 0.85}


def _telemetry():
    """Measured excitation, so the run reaches the Fisher/covariance step."""
    rng = np.random.RandomState(42)
    t = np.linspace(0.0, 5.0, 300)
    road = 0.010 * np.sin(2 * np.pi * 1.8 * t)
    y_meas, _ = simulate_quarter_car_response(
        m_s=300.0, k_s=28000.0, c=2100.0, k_t=200000.0, MR=0.85, t_eval=t, road_input=road
    )
    return {
        "vert_g": y_meas + rng.normal(0, 0.005, len(t)),
        "time": t,
        "damper_fl": road * 1000.0,
    }


def _assert_refused(rep):
    assert rep.identifiability_state == IdentifiabilityState.CALIBRATION_FAILED
    assert rep.covariance_matrix == []
    assert rep.overall_confidence == 0.0
    assert "cannot identify these parameters" in rep.evidence_summary
    assert all(p.is_identifiable is False for p in rep.calibrated_parameters)
    # Before the fix these were 0.05 * |value|, i.e. a 5% uncertainty from nowhere.
    assert all(p.std_error == 0.0 for p in rep.calibrated_parameters)
    assert all(p.confidence == 0.0 for p in rep.calibrated_parameters)
    # And nothing was presented as a calibrated value.
    assert all(p.calibrated_value == p.nominal_value for p in rep.calibrated_parameters)


def test_singular_fisher_refuses_the_calibration(monkeypatch):
    telem = _telemetry()

    def singular(*args, **kwargs):
        raise np.linalg.LinAlgError("Singular matrix")

    monkeypatch.setattr(pi.np.linalg, "inv", singular)
    rep = identify_suspension_parameters(telem, nominal_params=dict(NOMINAL))
    _assert_refused(rep)


def test_non_finite_fisher_refuses_the_calibration(monkeypatch):
    telem = _telemetry()

    def nan_matrix(matrix):
        return np.full_like(np.asarray(matrix, dtype=float), np.nan)

    monkeypatch.setattr(pi.np.linalg, "inv", nan_matrix)
    rep = identify_suspension_parameters(telem, nominal_params=dict(NOMINAL))
    _assert_refused(rep)
