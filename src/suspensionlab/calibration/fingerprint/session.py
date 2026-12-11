"""Synthetic logged sessions: what a customer's test day would have recorded.

A session is a sequence of runs over a known road input, sampled at a fixed
rate, with the sensor imperfections that decide how well any identifier can do:

* accelerometer noise given as a datasheet noise density over a bandwidth, not
  as a round "0.01 m/s^2", so the assumption can be checked against a part;
* suspension-travel noise in millimetres;
* per-channel gain error (accelerometer calibration certificates are good to a
  percent or two, a string pot to a few tenths);
* a road input that is *measured*, not known: a gain error and a per-run timing
  error, because a logger knows the cleat geometry and the wheel speed but not
  the exact instant the tyre reached it.

Every number below is an assumption with its basis stated, and the sensitivity
of the whole calibration to those assumptions is measured in
``studies.noise_sensitivity``. If the noise model is optimistic the coverage
result is optimistic with it, which is why the levels are inputs, not constants.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

import numpy as np

from suspensionlab.calibration.fingerprint.model import (
    G,
    QuarterCarTruth,
    TruthModel,
    simulate,
)


@dataclass(frozen=True)
class Run:
    """One pass over one piece of road."""

    height_m: float = 0.020        # cleat height; negative is a pothole
    length_m: float = 0.300        # along-road length of the cleat
    speed_kmh: float = 50.0
    settle_s: float = 0.35         # flat road before the cleat, for alignment
    duration_s: float = 1.60


@dataclass(frozen=True)
class Manoeuvre:
    """The runs a session is made of, and the sample rate they were logged at."""

    name: str = "cleat_sweep"
    runs: Sequence[Run] = (
        Run(0.010, 0.300, 40.0),
        Run(0.020, 0.300, 50.0),
        Run(0.005, 0.300, 60.0),
        Run(-0.015, 0.300, 45.0),
    )
    fs_hz: float = 500.0

    def total_samples(self) -> int:
        return int(round(sum(r.duration_s for r in self.runs) * self.fs_hz))


@dataclass(frozen=True)
class SensorModel:
    """Sensor and logging assumptions. All are stated so they can be argued with."""

    #: Accelerometer noise density [micro-g / sqrt(Hz)]. 100 ug/sqrt(Hz) is a
    #: mid-range automotive/industrial DC accelerometer; a lab-grade part is
    #: nearer 10-30 and a phone MEMS part nearer 300-1000.
    accel_density_ug_rthz: float = 100.0
    #: Noise bandwidth taken as 0.4 fs, the usual single-pole anti-alias budget.
    accel_bandwidth_hz: float | None = None
    #: Wheel accelerometer sees a harsher part with a wider range.
    wheel_accel_density_ug_rthz: float = 300.0
    #: Suspension travel sensor noise [m RMS]. A string pot or LVDT with a
    #: conditioned 16-bit channel is good to a few tenths of a millimetre.
    travel_noise_m: float = 0.0002
    #: One-sigma channel gain error [-]. A calibrated accelerometer's sensitivity
    #: error is a few tenths of a percent; an uncalibrated one is percent-level,
    #: which is a model error the identifier cannot represent and which dominates
    #: the residual (studies noise_sensitivity runs 2% to show the cost).
    accel_gain_sigma: float = 0.005
    travel_gain_sigma: float = 0.002
    #: Road-input amplitude error, one sigma [-]. A profilometer or a measured
    #: cleat is good to a couple of percent.
    road_gain_sigma: float = 0.005
    #: Per-run road-input timing error, one sigma as a fraction of elapsed time.
    #: Per-run alignment error as a fraction of elapsed time. Zero in the
    #: reference configuration: the input is taken as aligned, which a wheel-speed
    #: channel plus cleat detection achieves to a fraction of a millisecond. It is
    #: a separate sensitivity case because a 0.1% misalignment on a 100 m/s^2
    #: wheel-acceleration channel is hundreds of standard deviations, and it is
    #: indistinguishable from model error in the residual.
    road_timing_sigma: float = 0.0
    #: ADC resolution [bits] and full scale per channel, for quantisation.
    adc_bits: int = 16
    accel_full_scale_g: float = 5.0
    travel_full_scale_m: float = 0.100

    def accel_sigma(self, wheel: bool = False) -> float:
        density = (
            self.wheel_accel_density_ug_rthz if wheel else self.accel_density_ug_rthz
        )
        bandwidth = self.accel_bandwidth_hz or 0.4 * 500.0
        return density * 1e-6 * G * np.sqrt(bandwidth)


@dataclass
class Session:
    """A generated session: measured channels, the assumed road input, and the truth."""

    t: np.ndarray
    a_s: np.ndarray
    a_u: np.ndarray
    x_susp: np.ndarray
    z_r: np.ndarray
    fs_hz: float
    run_index: np.ndarray
    truth: QuarterCarTruth
    generator: TruthModel
    sigma: dict[str, float]
    sigma_rel: dict[str, float] = field(default_factory=dict)
    road_known: bool = True
    meta: dict = field(default_factory=dict)

    @property
    def n_samples(self) -> int:
        return int(self.t.size)

    @property
    def dz_r(self) -> np.ndarray:
        return np.gradient(self.z_r, 1.0 / self.fs_hz)


def _cleat(
    t: np.ndarray, run: Run, speed_ms: float, timing_error: float
) -> np.ndarray:
    """Road height under the wheel for one run, as a half-sine cleat."""
    v = speed_ms * (1.0 + timing_error)
    x = v * t - run.settle_s * speed_ms
    inside = (x > 0.0) & (x < run.length_m)
    return np.where(
        inside, run.height_m * np.sin(np.pi * np.clip(x, 0.0, run.length_m) / run.length_m), 0.0
    )


def generate_session(
    truth: QuarterCarTruth | TruthModel,
    manoeuvre: Manoeuvre | None = None,
    sensors: SensorModel | None = None,
    seed: int = 0,
    measure_road: bool = True,
) -> Session:
    """Simulate one logged session and corrupt it the way a real one is corrupted.

    ``measure_road=False`` produces the session a customer actually has when
    nobody put a profilometer on the car: the three motion channels and no road
    input. The identifier refuses it rather than fitting, because a quarter car
    observed without its input cannot separate the road from the suspension.
    """
    manoeuvre = manoeuvre or Manoeuvre()
    sensors = sensors or SensorModel()
    model = truth if isinstance(truth, TruthModel) else TruthModel(car=truth)
    rng = np.random.default_rng(seed)
    fs = manoeuvre.fs_hz

    z_true_parts, z_meas_parts, run_parts = [], [], []
    for k, run in enumerate(manoeuvre.runs):
        n = int(round(run.duration_s * fs))
        t = np.arange(n) / fs
        nominal = run.speed_kmh / 3.6
        timing = rng.normal(0.0, sensors.road_timing_sigma)
        z_true_parts.append(_cleat(t, run, nominal, timing))
        z_meas_parts.append(_cleat(t, run, nominal, 0.0))
        run_parts.append(np.full(n, k))

    z_true = np.concatenate(z_true_parts)
    z_nominal = np.concatenate(z_meas_parts)
    run_index = np.concatenate(run_parts)
    dz_true = np.gradient(z_true, 1.0 / fs)

    y = simulate(model, z_true, dz_true, fs)

    sigma = {
        "a_s": sensors.accel_sigma(False),
        "a_u": sensors.accel_sigma(True),
        "x_susp": sensors.travel_noise_m,
    }

    def measure(signal: np.ndarray, sigma: float, gain_sigma: float, full_scale: float) -> np.ndarray:
        gained = signal * (1.0 + rng.normal(0.0, gain_sigma))
        noisy = gained + rng.normal(0.0, sigma, signal.size)
        lsb = 2.0 * full_scale / (2 ** sensors.adc_bits)
        return np.round(noisy / lsb) * lsb

    a_s = measure(y["a_s"], sigma["a_s"], sensors.accel_gain_sigma, sensors.accel_full_scale_g * G)
    a_u = measure(y["a_u"], sigma["a_u"], sensors.accel_gain_sigma, sensors.accel_full_scale_g * G)
    x_susp = measure(y["x_susp"], sigma["x_susp"], sensors.travel_gain_sigma, sensors.travel_full_scale_m)
    z_measured = z_nominal * (1.0 + rng.normal(0.0, sensors.road_gain_sigma))

    n_total = z_true.size
    return Session(
        t=np.arange(n_total) / fs,
        a_s=a_s,
        a_u=a_u,
        x_susp=x_susp,
        z_r=z_measured if measure_road else None,
        fs_hz=fs,
        road_known=measure_road,
        run_index=run_index,
        truth=model.car,
        generator=model,
        sigma=sigma,
        sigma_rel={
            "a_s": sensors.accel_gain_sigma,
            "a_u": sensors.accel_gain_sigma,
            "x_susp": sensors.travel_gain_sigma,
        },
        meta={
            "seed": seed,
            "manoeuvre": manoeuvre.name,
            "runs": [r.__dict__ for r in manoeuvre.runs],
            "sensors": sensors.__dict__,
            "road_gain": float(z_measured[np.argmax(np.abs(z_nominal))] / z_nominal[np.argmax(np.abs(z_nominal))]),
        },
    )


__all__ = ["Run", "Manoeuvre", "SensorModel", "Session", "generate_session"]
