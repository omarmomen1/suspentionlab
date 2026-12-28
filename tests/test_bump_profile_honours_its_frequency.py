"""A bump or pothole profile is the frequency it was asked for, not a fixed 0.35 s shape.

Measured on master cb7fcab before this file existed: `_road_profile_fn` read `profile.frequency`
once and used it only for the sine. The bump and pothole branches were a half-sine over a fixed
window, 0.30 to 0.65 s, so their real frequency was 1 / (2 * 0.35) = 1.4286 Hz whatever the caller
sent - while /half-car offers a Frequency box for every profile type and prints it back in the
summary. A user who selected Single Bump, typed 1 Hz and pressed run got a 1.43 Hz bump and a panel
that said "1.0 Hz".

These tests assert the road input, not a solver result, because the claim is about the excitation:

  * two profiles that differ only in frequency produce different road inputs;
  * the support of a half-sine of frequency f is [0.30, 0.30 + 1/(2f)];
  * the peak is the amplitude, at the middle of that window;
  * the derivative is the derivative of that half-sine, not of the old one - it feeds the damper
    directly, so a wrong derivative is worse than a wrong shape;
  * a frequency that has no width is refused rather than run.

The pothole profile is the same construction with the sign flipped, so it gets the same assertions.
"""

from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.quarter_car import (
    QuarterCarParams,
    RoadProfile,
    _road_profile_fn,
    run_quarter_car_analysis,
)

START_S = 0.30
AMPLITUDE = 0.05


def _excitation(profile_type: str, frequency: float):
    profile = RoadProfile(
        profile_type=profile_type,
        amplitude=AMPLITUDE,
        frequency=frequency,
        duration=2.0,
    )
    return _road_profile_fn(profile)


def _support(t: np.ndarray, z: np.ndarray) -> tuple[float, float]:
    """The first and last time the road is off zero."""
    moved = np.flatnonzero(np.abs(z) > 0.0)
    return float(t[moved[0]]), float(t[moved[-1]])


@pytest.mark.parametrize("profile_type", ["bump", "pothole"])
def test_the_frequency_moves_the_bump(profile_type):
    """Two profiles that differ only in frequency must not produce the same road."""
    t = np.linspace(0.0, 2.0, 20001)

    z_1hz, _ = _excitation(profile_type, 1.0)
    z_2hz, _ = _excitation(profile_type, 2.0)

    assert not np.array_equal(z_1hz(t), z_2hz(t)), (
        f"a {profile_type} at 1 Hz and at 2 Hz produced the same road input: the frequency field "
        f"is not reaching the profile"
    )


@pytest.mark.parametrize("profile_type", ["bump", "pothole"])
@pytest.mark.parametrize("frequency", [1.0, 2.0, 5.0])
def test_the_width_is_the_frequency_s_width(profile_type, frequency):
    """A half-sine of frequency f spans 1/(2f) seconds, starting at 0.30 s."""
    t = np.linspace(0.0, 2.0, 200001)
    z, _ = _excitation(profile_type, frequency)

    first, last = _support(t, z(t))
    half = 1.0 / (2.0 * frequency)

    assert first == pytest.approx(START_S, abs=2e-3), (
        f"the {profile_type} starts at {first:.4f} s, not at {START_S} s"
    )
    assert last == pytest.approx(START_S + half, abs=2e-3), (
        f"a {frequency} Hz {profile_type} ends at {last:.4f} s; a half-sine of {frequency} Hz "
        f"spans {half:.4f} s and must end at {START_S + half:.4f} s"
    )


@pytest.mark.parametrize("profile_type", ["bump", "pothole"])
def test_the_peak_is_the_amplitude_at_the_middle_of_the_window(profile_type):
    """The peak is the amplitude, at 0.30 + 1/(4f) - so the width is not being read off a flat array."""
    frequency = 2.0
    half = 1.0 / (2.0 * frequency)
    t = np.linspace(0.0, 2.0, 200001)
    z, _ = _excitation(profile_type, frequency)

    values = z(t)
    peak_time = float(t[int(np.argmax(np.abs(values)))])

    assert peak_time == pytest.approx(START_S + half / 2.0, abs=2e-3)
    assert abs(float(np.max(np.abs(values)))) == pytest.approx(AMPLITUDE, rel=1e-6)


@pytest.mark.parametrize("profile_type", ["bump", "pothole"])
def test_the_derivative_is_the_derivative_of_this_half_sine(profile_type):
    """dz/dt must be the analytic derivative of the half-sine that is actually there.

    A wrong derivative is worse than a wrong shape: it is the road velocity, and it feeds the damper
    directly. Checked against a central difference of the profile itself, not against a formula.
    """
    frequency = 2.0
    half = 1.0 / (2.0 * frequency)
    z, dz = _excitation(profile_type, frequency)

    t = np.linspace(START_S + 0.02, START_S + half - 0.02, 200)
    h = 1e-6
    numeric = (z(t + h) - z(t - h)) / (2.0 * h)

    assert np.allclose(dz(t), numeric, rtol=1e-4, atol=1e-3), (
        f"the {profile_type} road velocity does not match the derivative of its own profile"
    )


def test_a_frequency_with_no_width_is_refused():
    """Zero, negative or non-finite has no half-width; it must refuse rather than run a no-op."""
    for bad in (0.0, -1.0, float("nan"), float("inf")):
        profile = RoadProfile(profile_type="bump", amplitude=AMPLITUDE, frequency=bad, duration=1.0)
        with pytest.raises(ValueError, match="frequency"):
            _road_profile_fn(profile)


def test_the_default_frequency_is_honoured_too():
    """The default is 2.0 Hz, so the default bump is 0.25 s wide - not the old 0.35 s."""
    t = np.linspace(0.0, 2.0, 200001)
    z, _ = _excitation("bump", RoadProfile().frequency)

    _, last = _support(t, z(t))
    assert last == pytest.approx(START_S + 0.25, abs=2e-3)


# ─────────────────────────────────────────────────────────────────────────────
# The solver-side consequence, pinned directly.
#
# Until this test existed nothing in the suite pinned a bump-derived number: when the width
# changed, the only tests that failed were two verdict scores, and they failed for a reason a
# reader had to reconstruct. Peak travel is a published figure, so it gets its own pin.
# ─────────────────────────────────────────────────────────────────────────────

def test_peak_travel_on_the_default_bump_is_pinned_by_its_own_number():
    """0.05 m at the default 2.0 Hz: 95.27 mm now, 91.02 mm at the old fixed 0.35 s width.

    Same car both times - m_s 300, m_u 135, k_s 25000, c 2050, k_t 200000, the body
    tests/test_wave68_report_evaluation_honesty.py posts to the verdict route - so the only
    difference is the excitation width. Transmissibility does not move, because it is a
    frequency-domain quantity that never reads the bump.
    """
    car = QuarterCarParams(m_s=300.0, m_u=135.0, k_s=25000.0, c=2050.0, k_t=200000.0)

    now = run_quarter_car_analysis(
        car, RoadProfile(profile_type="bump", amplitude=AMPLITUDE, duration=2.0)
    )
    before = run_quarter_car_analysis(
        car,
        RoadProfile(
            profile_type="bump",
            amplitude=AMPLITUDE,
            duration=2.0,
            frequency=1.0 / (2.0 * 0.35),
        ),
    )

    assert now.peak_susp_travel * 1000.0 == pytest.approx(95.2685, abs=5e-4)
    assert before.peak_susp_travel * 1000.0 == pytest.approx(91.0221, abs=5e-4)
    # The travel rose because the input did: a 0.25 s half-sine reaches 0.628 m/s of road
    # velocity at the same amplitude, against 0.449 m/s over 0.35 s.
    assert now.peak_susp_travel > before.peak_susp_travel
    assert now.peak_transmissibility == pytest.approx(before.peak_transmissibility, abs=1e-9)
