"""
tests/test_telemetry_damper_units_and_bounds.py
===============================================
The /digital-twin anomaly panel reported a unit mistake as five damper impacts.

`_detect_channel_events` picks a damper channel out by name, compares the raw numbers against a
0.60 m/s threshold and prints them with "m/s" appended. Nothing in that path knows the channel's
unit. The page sends the demo trace in mm/s (the chart on the same page labels the channel
"Damper Vel FL [mm/s]", nominal range +/-600 mm/s), so a 25 mm/s sine rising from rest cleared a
0.60 m/s threshold on its first five samples and was reported as 3.74 to 17.04 m/s of damper
piston velocity at t = 0.01..0.05 s. A GT damper peaks around 2 to 3 m/s.

Three faults are pinned here:

1. the unit is not normalised, so mm/s is read as m/s (the factor is 1000);
2. the first five over-threshold samples are taken in time order rather than the five largest,
   which is why any trace rising from rest prints a rising series;
3. there is no physical bound, so an impossible number is reported as an impact instead of being
   refused.

The fix normalises the unit at the boundary, ranks by magnitude with a minimum separation, and
refuses a value past the physical limit with one notice naming the observed maximum. A clamp
would be a lie; a refusal with a named cause tells the customer something true about the file.
"""

import numpy as np
import pytest

from suspensionlab.physics.telemetry_decimation import decimate_telemetry_trace

#: The engineering requirement, stated here rather than read back off the detector: a high-speed
#: damper impact is 0.60 m/s of piston velocity, and a car damper does not reach 5 m/s.
IMPACT_THRESHOLD_MPS = 0.60
PHYSICAL_MAX_MPS = 5.0


def _trace(values, ts, channel_unit=None, target_points=None, channel_name="damper_vel_fl"):
    """Decimate one channel and hand back the whole trace, so events and data can both be read."""
    kwargs = {} if channel_unit is None else {"channel_unit": channel_unit}
    return decimate_telemetry_trace(
        timestamps=ts,
        values=values,
        channel_name=channel_name,
        target_points=len(ts) if target_points is None else target_points,
        detect_events=True,
        **kwargs,
    )


def _of_type(events, event_type):
    return [e for e in events if e.event_type == event_type]


def test_mm_per_second_channel_below_the_threshold_reports_no_impact():
    """A 0-20 mm/s channel is 0-0.02 m/s: nothing in it is a 0.60 m/s impact.

    Read as m/s, the same trace clears the threshold on nearly every sample, which is how a
    millimetre channel became seventeen metres per second of piston velocity.
    """
    ts = np.arange(0.0, 1.0, 0.01)
    values = np.linspace(0.0, 20.0, ts.size)

    trace = _trace(values, ts, channel_unit="mm/s")

    assert _of_type(trace.events_detected, "DAMPER_SPIKE") == []
    assert [e.description for e in trace.events_detected if "m/s" in e.description] == []
    # The chart still draws the file's own numbers in the file's own unit.
    assert np.max(trace.values) == pytest.approx(20.0)


def test_startup_ramp_in_mm_per_second_is_not_an_impact_and_the_real_pulse_is():
    """A 0-17 mm/s ramp over the first 50 ms plus one 1.2 m/s pulse at 30 s is one event."""
    dt = 0.001
    ts = np.arange(0.0, 31.0, dt)
    values = np.zeros_like(ts)

    ramp = ts <= 0.05
    values[ramp] = np.linspace(0.0, 17.0, int(ramp.sum()))  # mm/s, the reported startup transient
    pulse_time_s = 30.0
    expected_peak_mps = 1.2
    values[int(round(pulse_time_s / dt))] = expected_peak_mps * 1000.0  # mm/s

    spikes = _of_type(_trace(values, ts, channel_unit="mm/s").events_detected, "DAMPER_SPIKE")

    assert len(spikes) == 1
    assert spikes[0].timestamp_s == pytest.approx(pulse_time_s)
    assert spikes[0].peak_value == pytest.approx(expected_peak_mps)


def test_one_impact_spanning_five_samples_is_one_event():
    """Fifty milliseconds of one impact is one impact, not five adjacent events."""
    dt = 0.01
    ts = np.arange(0.0, 1.0, dt)
    values = np.zeros_like(ts)
    impact_start = 40  # t = 0.40 s
    values[impact_start:impact_start + 5] = [0.9, 1.4, 1.1, 0.8, 0.7]

    spikes = _of_type(_trace(values, ts).events_detected, "DAMPER_SPIKE")

    assert len(spikes) == 1
    assert spikes[0].peak_value == pytest.approx(1.4)
    # The peak sample is the second of the five, so its time is derived rather than written out.
    assert spikes[0].timestamp_s == pytest.approx(impact_start * dt + dt)


def test_impossible_value_is_refused_and_the_maximum_is_named():
    """40 m/s is not a damper impact. It is a scaling problem, and the panel says so."""
    dt = 0.01
    ts = np.arange(0.0, 2.0, dt)
    values = np.zeros_like(ts)
    observed_max_mps = 40.0
    values[100] = observed_max_mps

    events = _trace(values, ts).events_detected

    assert _of_type(events, "DAMPER_SPIKE") == []
    suspect = _of_type(events, "UNIT_SUSPECT")
    assert len(suspect) == 1
    assert f"{observed_max_mps:.2f}" in suspect[0].description
    assert observed_max_mps > PHYSICAL_MAX_MPS


def test_single_genuine_impact_is_still_reported():
    """The ordinary case the detector exists for: one 0.7 m/s impact at t = 12.0 s."""
    dt = 0.01
    ts = np.arange(0.0, 20.0, dt)
    values = np.zeros_like(ts)
    impact_time_s = 12.0
    expected_peak_mps = 0.7
    values[int(round(impact_time_s / dt))] = expected_peak_mps

    spikes = _of_type(_trace(values, ts).events_detected, "DAMPER_SPIKE")

    assert len(spikes) == 1
    assert spikes[0].timestamp_s == pytest.approx(impact_time_s)
    assert spikes[0].peak_value == pytest.approx(expected_peak_mps)
    assert expected_peak_mps > IMPACT_THRESHOLD_MPS


def test_the_largest_impacts_are_reported_not_the_first_ones():
    """Five small bumps early and five bigger ones later: the panel shows the bigger ones.

    Taking the first five in time order is why a trace that starts at rest prints a rising
    series. Ranking by magnitude is what the comment in the function always claimed.
    """
    dt = 0.01
    ts = np.arange(0.0, 6.0, dt)
    values = np.zeros_like(ts)
    early_mps = 0.65
    late_mps = 1.9
    late_times_s = [3.50, 4.00, 4.50, 5.00, 5.50]
    for t in [0.50, 1.00, 1.50, 2.00, 2.50]:
        values[int(round(t / dt))] = early_mps
    for t in late_times_s:
        values[int(round(t / dt))] = late_mps

    spikes = _of_type(_trace(values, ts).events_detected, "DAMPER_SPIKE")

    assert [round(s.timestamp_s, 2) for s in spikes] == late_times_s
    assert all(s.peak_value == pytest.approx(late_mps) for s in spikes)


def test_a_channel_that_names_its_own_unit_is_read_in_that_unit():
    """A real upload often carries the unit in the channel name, as the page's chart does."""
    ts = np.arange(0.0, 1.0, 0.01)
    values = np.linspace(0.0, 20.0, ts.size)

    trace = _trace(values, ts, channel_name="Damper Vel FL [mm/s]")

    assert _of_type(trace.events_detected, "DAMPER_SPIKE") == []


def test_bucketed_decimation_applies_the_same_rules_as_the_raw_path():
    """The endpoint decimates to a point budget, so the bucketed branch is the live one."""
    dt = 0.01
    ts = np.arange(0.0, 30.0, dt)
    values = np.zeros_like(ts)
    values[ts <= 0.05] = np.linspace(0.0, 17.0, int((ts <= 0.05).sum()))  # mm/s ramp
    impact_time_s = 12.8
    expected_peak_mps = 0.75
    values[int(round(impact_time_s / dt))] = expected_peak_mps * 1000.0  # mm/s

    trace = _trace(values, ts, channel_unit="mm/s", target_points=500)

    spikes = _of_type(trace.events_detected, "DAMPER_SPIKE")
    assert trace.lod_level == "OVERVIEW"
    assert len(spikes) == 1
    assert spikes[0].timestamp_s == pytest.approx(impact_time_s)
    assert spikes[0].peak_value == pytest.approx(expected_peak_mps)


def test_a_declared_unit_that_cannot_be_converted_is_refused_rather_than_assumed():
    """An unknown unit is not silently read as m/s: the panel names it and reports nothing."""
    ts = np.arange(0.0, 1.0, 0.01)
    values = np.zeros_like(ts)
    values[50] = 3.0

    events = _trace(values, ts, channel_unit="furlongs/fortnight").events_detected

    assert _of_type(events, "DAMPER_SPIKE") == []
    suspect = _of_type(events, "UNIT_SUSPECT")
    assert len(suspect) == 1
    assert "furlongs/fortnight" in suspect[0].description


@pytest.mark.asyncio
async def test_the_unit_survives_the_http_boundary(authenticated_client):
    """The page declares mm/s on the wire, so the detector converts before it compares.

    The same body with no declared unit is the legacy contract: it cannot be read as m/s
    without inventing 25 m/s of piston velocity, so it is refused with a named cause instead.
    """
    timestamps = [i * 0.01 for i in range(200)]
    millimetres_per_second = [25.0 * float(np.sin(i * 0.01 * 15.0)) for i in range(200)]
    payload = {
        "timestamps": timestamps,
        "values": millimetres_per_second,
        "channel_name": "damper_vel_fl",
        "target_points": 200,
    }

    declared = await authenticated_client.post(
        "/api/v1/telemetry/decimate", json={**payload, "channel_unit": "mm/s"}
    )
    assert declared.status_code == 200
    assert [e for e in declared.json()["events"] if e["type"] == "DAMPER_SPIKE"] == []

    undeclared = await authenticated_client.post("/api/v1/telemetry/decimate", json=payload)
    assert undeclared.status_code == 200
    undeclared_events = undeclared.json()["events"]
    assert [e for e in undeclared_events if e["type"] == "DAMPER_SPIKE"] == []
    assert [e for e in undeclared_events if e["type"] == "UNIT_SUSPECT"] != []
