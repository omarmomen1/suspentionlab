"""The refusal gate in front of the twin's vertical identification.

The estimator in `backend/services/digital_twin.py` will fit a ride frequency to
any spectrum. Tested blind on eleven laps of one real VW Golf GTI at Thunderhill
West (200 Hz, Stanford deposit) it returned 0.50-2.48 Hz against a 1.32 Hz
reference, with confidence 0.58-0.73 on every wrong answer, because a lap on a
smooth track has no ride-mode bump and confidence was computed from sample count
and sample rate rather than from whether a peak exists.

These tests pin the gate that stands in front of it:

  * a record with no ride-band peak refuses, with the number it was judged on;
  * the failing case - a low-excitation window of that lap - refuses;
  * a record that does contain a resonance still identifies.

The numbers behind the thresholds, and the case the gate cannot decide, are in
docs/twin_refusal_gate.md.
"""
from __future__ import annotations

import glob
import pathlib

import numpy as np
import pytest
from scipy.signal import StateSpace, butter, lsim, sosfilt

from suspensionlab.backend.services.digital_twin import (
    MIN_RIDE_BAND_SHARE,
    PEAK_PROMINENCE_FLOOR,
    identify_from_telemetry_csv,
    identify_from_vertical_accel,
)

BASE_PARAMS = {"m_s": 423.0, "MR": 0.95, "k_s": 32000.0, "c": 2900.0}
FS = 200.0


def _t(duration_s: float, fs: float = FS) -> np.ndarray:
    return np.arange(0.0, duration_s, 1.0 / fs)


def known_resonance(f_n_hz: float = 1.3, zeta: float = 0.3,
                    duration_s: float = 60.0, fs: float = FS, seed: int = 11):
    """Body vertical acceleration of a sprung mass on a known spring and damper.

    White noise, band-limited to 8 Hz, drives a single-degree-of-freedom body
    (natural frequency f_n_hz, damping ratio zeta); the returned channel is the
    body's acceleration in g, which is exactly what identification consumes.
    A real quarter car's body mode is the same second-order system.
    """
    rng = np.random.default_rng(seed)
    t = _t(duration_s, fs)
    forcing = sosfilt(butter(2, 8.0 / (fs / 2), btype="low", output="sos"), rng.normal(0, 1, t.size))
    wn = 2 * np.pi * f_n_hz
    system = StateSpace(
        np.array([[0.0, 1.0], [-wn**2, -2 * zeta * wn]]),
        np.array([[0.0], [1.0]]),
        np.array([[-wn**2, -2 * zeta * wn]]),
        np.array([[0.0]]),
    )
    _, accel_mps2, _ = lsim(system, forcing, t)
    return t, accel_mps2 / 9.81


def lap_like_window(duration_s: float = 10.0, fs: float = FS, seed: int = 5):
    """A record with the measured signature of the failing Golf window.

    Measured on 2023-11_3.csv, 10-20 s: the ride band (0.5-5 Hz) holds 4.2% of
    the vertical-acceleration variance, the largest in-band value is at 2.54 Hz
    and it stands 2.4x above the surrounding floor. Reproduced here as a
    dominant 0.30 Hz component (cornering and braking) plus a small 3.1 Hz
    component plus noise, so the test needs no licensed data file.
    """
    rng = np.random.default_rng(seed)
    t = _t(duration_s, fs)
    g = (0.25 * np.sin(2 * np.pi * 0.30 * t)
         + 0.05 * np.sin(2 * np.pi * 3.10 * t)
         + 0.02 * rng.normal(0, 1, t.size))
    return t, g


def run(time_s, vert_g):
    return identify_from_vertical_accel(list(time_s), list(vert_g), BASE_PARAMS)


# ── the three cases the fix is judged on ────────────────────────────────────

def test_low_excitation_lap_window_refuses():
    """The window that answered 1.67 Hz must refuse, and say what it saw.

    Its prominence clears the floor - the largest in-band value is a real
    feature of that spectrum - so this case is decided by the ride-band share,
    which is why the gate has that second condition.
    """
    t, g = lap_like_window()
    out = run(t, g)

    assert out["identifiability_state"] == "REFUSED"
    assert out["gate"]["code"] == "ride_band_not_excited"
    assert out["identified_params"] == {}
    assert out["deltas"] == {}
    assert out["f_n_hz"] is None
    assert out["zeta"] is None
    assert out["confidence"] == 0.0
    assert out["gate"]["band_share"] < MIN_RIDE_BAND_SHARE
    assert out["gate"]["prominence"] > PEAK_PROMINENCE_FLOOR, (
        "this window's peak is prominent; only the ride-band share separates it"
    )
    assert "Ride band not excited" in out["reason"]


def test_pure_12_hz_sine_refuses():
    """Nothing in the ride band at all: the old code answered 5.0 Hz at 0.73."""
    t = _t(60.0)
    out = run(t, 0.3 * np.sin(2 * np.pi * 12.0 * t))

    assert out["identifiability_state"] == "REFUSED"
    assert out["gate"]["code"] == "no_ride_band_peak"
    assert out["gate"]["band_share"] == pytest.approx(0.0, abs=1e-9)
    assert out["confidence"] == 0.0
    assert out["identified_params"] == {}


def test_synthetic_resonance_still_identifies():
    """The gate must not refuse a record that has a peak to measure."""
    t, g = known_resonance(f_n_hz=1.3, zeta=0.3)
    out = run(t, g)

    assert out["identifiability_state"] == "IDENTIFIED"
    assert out["gate"]["passed"] is True
    assert out["gate"]["prominence"] > PEAK_PROMINENCE_FLOOR
    assert out["gate"]["band_share"] > MIN_RIDE_BAND_SHARE
    assert out["identified_params"], "a real peak must still produce a spring rate"
    assert out["confidence"] > 0.5
    # The peak the gate passed is the resonance, not something else in the band.
    assert abs(out["f_peak_hz"] - 1.3) < 0.3


# ── every other input with no ride-band peak ────────────────────────────────

@pytest.mark.parametrize("f0_hz", [6.0, 8.0, 10.0, 15.0, 20.0, 25.0, 40.0])
def test_out_of_band_sines_refuse(f0_hz):
    t = _t(60.0)
    out = run(t, 0.3 * np.sin(2 * np.pi * f0_hz * t))
    assert out["identifiability_state"] == "REFUSED"
    assert out["identified_params"] == {}


def test_white_noise_refuses():
    t = _t(60.0)
    rng = np.random.default_rng(7)
    out = run(t, rng.normal(0, 0.05, t.size))
    assert out["identifiability_state"] == "REFUSED"


def test_low_frequency_drift_refuses():
    """A lap's acceleration is mostly outside the ride band; so is this."""
    t = _t(60.0)
    out = run(t, 0.4 * np.sin(2 * np.pi * 0.25 * t) + 0.05 * np.sin(2 * np.pi * 0.10 * t))
    assert out["identifiability_state"] == "REFUSED"
    # A tilt has a largest in-band value but no peak standing above the floor.
    assert out["gate"]["code"] == "no_ride_band_peak"


def test_integrating_noise_refuses():
    """A drifting sensor integrates to a 1/f spectrum: no peak, just a tilt."""
    t = _t(60.0)
    rng = np.random.default_rng(7)
    out = run(t, np.cumsum(rng.normal(0, 0.01, t.size)))
    assert out["identifiability_state"] == "REFUSED"


def test_in_band_tone_still_identifies():
    """A tone inside the band is a peak: the gate keeps the old behaviour."""
    t = _t(60.0)
    out = run(t, 0.3 * np.sin(2 * np.pi * 1.5 * t))
    assert out["identifiability_state"] == "IDENTIFIED"
    assert out["identified_params"]


# ── the refusal is a result, and it does not move the car ───────────────────

class _StubSession:
    class _Sync:
        expire_on_commit = True

    sync_session = _Sync()


class _StubTwin:
    car_ref = "GOLF-VII-GTI"
    setup_ref = "BASELINE"
    calibration_count = 4
    base_params = {"m_s": 423.0, "k_s": 32000.0, "c": 2900.0, "MR": 0.95}
    calibrated_params = {"m_s": 423.0, "k_s": 31000.0, "c": 2800.0, "MR": 0.95}


def test_a_refused_calibration_leaves_the_twin_where_it_was():
    """No parameter, no learning observation, no count: the twin does not move."""
    import asyncio

    from suspensionlab.backend.services.digital_twin import calibrate_twin

    t, g = lap_like_window()
    csv = "time_s,vert_g\n" + "\n".join(f"{ti:.5f},{gi:.6f}" for ti, gi in zip(t, g))
    twin = _StubTwin()
    before = dict(twin.calibrated_params)

    result = asyncio.run(calibrate_twin(_StubSession(), twin, csv))

    assert result["identified"] is False
    assert result["identification"]["identifiability_state"] == "REFUSED"
    assert result["calibrated_params"] == before
    assert twin.calibrated_params == before
    assert twin.calibration_count == 4
    assert "Ride band not excited" in result["message"]


def test_csv_entry_point_refuses_the_same_way():
    t, g = lap_like_window()
    csv = "time_s,vert_g\n" + "\n".join(f"{ti:.5f},{gi:.6f}" for ti, gi in zip(t, g))
    out = identify_from_telemetry_csv(csv, BASE_PARAMS)
    assert out["identifiability_state"] == "REFUSED"
    assert out["identified_params"] == {}


# ── the real car, when the licensed data is on disk ─────────────────────────

GOLF_PATTERNS = (
    "data/validation/stanford_thunderhill/2023-11_*.csv",
    "data/external/2023-11_*.csv",
)


def _golf_files():
    repo = pathlib.Path(__file__).resolve().parents[1]
    found = []
    for pattern in GOLF_PATTERNS:
        found.extend(sorted(glob.glob(str(repo / pattern))))
    return found


@pytest.mark.skipif(not _golf_files(),
                    reason="Stanford VW Golf laps are licensed CC BY-SA data, fetched outside the repo")
def test_every_real_golf_lap_refuses():
    """Eleven laps of one car: none of them supports a ride frequency."""
    import pandas as pd

    files = _golf_files()
    assert len(files) >= 11
    outcomes = []
    for path in files:
        frame = pd.read_csv(path, comment="#")
        t = frame["t_s"].to_numpy(float)
        g = frame["azCG_mps2"].to_numpy(float) / 9.81
        out = run(t, g)
        outcomes.append((path, out["identifiability_state"], out["gate"]["band_share"]))
    assert all(state == "REFUSED" for _, state, _ in outcomes), outcomes
    assert all(share < MIN_RIDE_BAND_SHARE for _, _, share in outcomes), outcomes
