"""The half-car solver takes the whole car's sprung mass, so the cockpit must send the car's.

`HalfCarParams.m_s` is documented as the total sprung mass (half_car.py:46) and the model
drives a single body state: the body acceleration row is `A[1,0] = -(k_sf + k_sr) / m_s`
(half_car.py:233), with one pitch inertia about that body. The cockpit was sending a
per-corner mass into it - `p_dict.get("m_s", 640.0)`, and `p_dict` always carried the
module's 320 - so the half car simulated a car a quarter of the weight it was told about,
and it never passed the unsprung mass at all: `m_uf`/`m_ur` stayed at the dataclass
defaults of 40 kg whatever the vehicle said.
"""
import numpy as np
import pytest

from suspensionlab.backend.services.telemetry_correlation_service import (
    TelemetryCorrelationService as S,
)


def _trace():
    rng = np.random.RandomState(7)
    t = np.arange(0, 20, 0.01)
    return {
        "time": t.tolist(),
        "vert_g": (0.35 * np.sin(2 * np.pi * 1.8 * t) + 0.05 * rng.randn(len(t))).tolist(),
        "pitch_deg": (1.2 * np.sin(2 * np.pi * 0.5 * t) + 0.1 * rng.randn(len(t))).tolist(),
        "rh_fl": (32 + 3 * np.sin(2 * np.pi * 1.7 * t)).tolist(),
    }


def _capture(monkeypatch):
    import suspensionlab.physics.half_car as half_car

    seen = {}
    real = half_car.HalfCarParams

    class Spy(real):
        def __init__(self, **kwargs):
            seen.update(kwargs)
            super().__init__(**kwargs)

    monkeypatch.setattr(half_car, "HalfCarParams", Spy)
    return seen


def test_the_half_car_gets_four_corners_of_sprung_mass(monkeypatch):
    seen = _capture(monkeypatch)
    S.compare_measured_vs_model(
        telemetry_data=_trace(), model_type="half_car", model_params={"m_s": 300.0, "m_u": 35.0}
    )
    assert seen["m_s"] == pytest.approx(4 * 300.0)


def test_the_half_car_gets_the_cars_unsprung_mass_per_axle(monkeypatch):
    seen = _capture(monkeypatch)
    S.compare_measured_vs_model(
        telemetry_data=_trace(), model_type="half_car", model_params={"m_s": 300.0, "m_u": 35.0}
    )
    assert seen["m_uf"] == pytest.approx(35.0)
    assert seen["m_ur"] == pytest.approx(35.0)


def test_the_half_car_gets_the_class_typical_assumption_when_the_car_says_nothing(monkeypatch):
    from suspensionlab.physics.corner_mass import CLASS_TYPICAL_CORNER_MASS

    seen = _capture(monkeypatch)
    S.compare_measured_vs_model(telemetry_data=_trace(), model_type="half_car")
    assert seen["m_s"] == pytest.approx(4 * CLASS_TYPICAL_CORNER_MASS["m_s"])
    assert seen["m_uf"] == pytest.approx(CLASS_TYPICAL_CORNER_MASS["m_u"])
