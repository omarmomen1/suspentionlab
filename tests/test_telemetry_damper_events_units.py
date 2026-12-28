"""
tests/test_telemetry_damper_events_units.py
===========================================
The second damper detector guessed its unit the same way the first one did.

``detect_damper_velocity_spikes`` (physics/telemetry_events.py) is reachable from the correlation
page: the page posts its parsed channels to POST /api/v1/telemetry/events, and
``detect_all_vehicle_dynamics_events`` feeds the damper channel into that detector. It decided
what it was looking at from the size of the numbers - anything peaking above 15 was assumed to be
suspension travel in mm and differentiated, everything else was read as m/s - against a 0.48 m/s
threshold.

That is wrong in both directions. A piston velocity exported in mm/s (the unit the /digital-twin
chart labels the channel with) peaks well above 15, so it was differentiated as if it were travel,
which is the wrong quantity and the wrong unit. A travel channel in single-digit millimetres was
read as m/s, so 8 mm of travel became 8 m/s of piston velocity.

The fix reads the channel's own key and declared unit (a ``*_vel_*`` key is velocity, a travel
key is displacement in mm unless it says otherwise), converts once at the boundary, and refuses a
channel whose peak cannot be a car damper with one UNIT_SUSPECT notice naming the observed
maximum.
"""

import numpy as np
import pytest

from suspensionlab.physics.telemetry_events import (
    detect_all_vehicle_dynamics_events,
    detect_damper_velocity_spikes,
)

#: The engineering requirement, stated here rather than read back off the detector.
IMPACT_THRESHOLD_MPS = 0.48
PHYSICAL_MAX_MPS = 5.0


def _spikes(events):
    return [e for e in events if e.event_type == "DAMPER_SPIKE"]


def _suspects(events):
    return [e for e in events if e.event_type == "UNIT_SUSPECT"]


def _trace(seconds=20.0, dt=0.01):
    return np.arange(0.0, seconds, dt)


def test_velocity_channel_in_mm_s_is_not_differentiated():
    """700 mm/s of piston velocity is one 0.70 m/s kerb strike, not a differentiated travel signal."""
    t = _trace()
    damper_mm_s = 40.0 * np.cos(t * 12.0)
    impact_time_s = 12.8
    expected_peak_mps = 0.70
    damper_mm_s = damper_mm_s.copy()
    damper_mm_s[int(round(impact_time_s / 0.01))] = expected_peak_mps * 1000.0

    events = detect_all_vehicle_dynamics_events(
        {"time": t.tolist(), "damper_vel_fl": damper_mm_s.tolist()},
        channel_units={"damper_vel_fl": "mm/s"},
    )

    spikes = _spikes(events)
    assert len(spikes) == 1
    assert spikes[0].start_time == pytest.approx(impact_time_s, abs=0.02)
    assert spikes[0].source_data["peak_damper_velocity_ms"] == pytest.approx(expected_peak_mps, abs=0.01)
    assert _suspects(events) == []


def test_velocity_channel_in_mm_s_below_the_old_magnitude_guess_reports_nothing():
    """20 mm/s is 0.02 m/s: read as m/s it clears a 0.48 m/s threshold on nearly every sample."""
    t = _trace(seconds=5.0)
    damper_mm_s = 20.0 * np.sin(t * 15.0)

    events = detect_all_vehicle_dynamics_events(
        {"time": t.tolist(), "damper_vel_fl": damper_mm_s.tolist()},
        channel_units={"damper_vel_fl": "mm/s"},
    )

    assert _spikes(events) == []


def test_travel_channel_in_mm_is_differentiated_once_and_stays_quiet():
    """25 mm of suspension travel at 100 Hz is centimetres per second, not an impact."""
    t = _trace(seconds=10.0)
    travel_mm = 25.0 + 8.0 * np.sin(0.5 * t)

    events = detect_all_vehicle_dynamics_events({"time": t.tolist(), "rh_fl": travel_mm.tolist()})

    assert _spikes(events) == []
    assert _suspects(events) == []


def test_impossible_damper_value_is_refused_and_the_maximum_is_named():
    """40000 mm/s is 40 m/s. That is a scaling problem, and the event list says so."""
    t = _trace(seconds=5.0)
    damper_mm_s = np.zeros_like(t)
    observed_max_mps = 40.0
    damper_mm_s[100] = observed_max_mps * 1000.0

    events = detect_all_vehicle_dynamics_events(
        {"time": t.tolist(), "damper_vel_fl": damper_mm_s.tolist()},
        channel_units={"damper_vel_fl": "mm/s"},
    )

    assert _spikes(events) == []
    suspects = _suspects(events)
    assert len(suspects) == 1
    assert f"{observed_max_mps:.2f}" in suspects[0].source_data["reason"]
    assert suspects[0].source_data["peak_damper_velocity_ms"] == pytest.approx(observed_max_mps, abs=0.01)
    assert observed_max_mps > PHYSICAL_MAX_MPS


def test_a_velocity_key_with_no_declared_unit_is_still_read_as_m_s():
    """The historical reading for a bare *_vel_* key, and the bound catches it when it is wrong."""
    t = _trace(seconds=20.0)
    velocity_m_s = np.zeros_like(t)
    impact_time_s = 4.0
    expected_peak_mps = 1.2
    velocity_m_s[int(round(impact_time_s / 0.01))] = expected_peak_mps

    events = detect_all_vehicle_dynamics_events({"time": t.tolist(), "damper_vel_fl": velocity_m_s.tolist()})

    spikes = _spikes(events)
    assert len(spikes) == 1
    assert spikes[0].start_time == pytest.approx(impact_time_s, abs=0.02)
    assert spikes[0].source_data["peak_damper_velocity_ms"] == pytest.approx(expected_peak_mps, abs=0.01)
    assert expected_peak_mps > IMPACT_THRESHOLD_MPS


def test_the_detector_itself_no_longer_guesses_from_magnitude():
    """Handed m/s velocities, the detector uses them as they are, whatever their size."""
    t = _trace(seconds=5.0)
    velocity_m_s = np.zeros_like(t)
    velocity_m_s[100] = 1.0

    events = detect_damper_velocity_spikes(t, velocity_m_s, None)

    assert len(events) == 1
    assert events[0].source_data["peak_damper_velocity_ms"] == pytest.approx(1.0, abs=0.01)
