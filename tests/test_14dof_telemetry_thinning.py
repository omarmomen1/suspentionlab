"""
tests/test_14dof_telemetry_thinning.py
======================================
The 14-DOF channels go on the wire thinned: every 5th sample of the 100 Hz
record is kept (20 Hz), and the peak-bearing channels carry exact per-bucket
min/max arrays so a page can mark a true solver extremum it never received as a
line sample. This suite pins that contract:

  1. Kept samples are every THIN_FACTOR-th record sample, in order, unchanged.
  2. Bucket min/max are exact: a spike between kept samples appears in the
     extrema arrays at the right bucket, to the last digit.
  3. Lengths line up: len(kept) == len(min) == len(max) == ceil(n / factor), so
     bucket k always sits under kept sample k.
  4. Only the peak channels grow _min/_max keys; everything else is a bare
     thinned array, and the payload documents the transform in
     channels_thinning.
  5. An unrecorded run still yields empty lists, never an exception.
"""

import math

from suspensionlab.backend.api.lap_sim_wire import (
    PEAK_CHANNEL_PREFIXES,
    THIN_FACTOR,
    bucket_extrema,
    thin_channel,
    thin_payload,
)
from suspensionlab.physics.dynamic_lap_telemetry import CORNERS, RecordingLapSimulator


def _samples(n, fn):
    return [fn(i) for i in range(n)]


def test_kept_samples_are_every_factor_th_record_sample():
    values = _samples(23, lambda i: i * 0.5 - 3.0)
    kept, _, _ = thin_channel(values)
    assert kept == values[::THIN_FACTOR]
    assert len(kept) == math.ceil(len(values) / THIN_FACTOR)


def test_bucket_extrema_are_exact_and_carry_hidden_spikes():
    values = [0.0] * 11
    values[7] = 9.25  # inside bucket 1 (samples 5..9), never a kept sample
    values[3] = -4.5  # inside bucket 0
    kept, mins, maxs = thin_channel(values)
    assert 9.25 not in kept and -4.5 not in kept
    assert maxs[1] == 9.25
    assert mins[0] == -4.5
    assert maxs[0] == 0.0
    assert mins[2] == 0.0 and maxs[2] == 0.0  # short final bucket (sample 10)


def test_bucket_extrema_lengths_align_with_kept():
    for n in (0, 1, THIN_FACTOR - 1, THIN_FACTOR, THIN_FACTOR + 1, 37):
        values = _samples(n, lambda i: float(i % 3))
        kept, mins, maxs = thin_channel(values)
        expected = math.ceil(n / THIN_FACTOR) if n else 0
        assert len(kept) == len(mins) == len(maxs) == expected


def test_payload_thins_all_channels_and_marks_only_peak_channels():
    sim = RecordingLapSimulator()
    n = 12
    for corner in CORNERS:
        sim.samples[f"unsprung_travel_{corner}_mm"] = _samples(n, lambda i: i * 0.1)
        sim.samples[f"wheel_speed_{corner}_rads"] = _samples(n, lambda i: 100.0 + i)
    payload = thin_payload(sim.channels_payload())

    assert payload["channels_thinning"]["factor"] == THIN_FACTOR
    for corner in CORNERS:
        travel = payload[f"unsprung_travel_{corner}_mm"]
        assert len(travel) == math.ceil(n / THIN_FACTOR)
        assert payload[f"unsprung_travel_{corner}_mm_max"][0] == max(sim.samples[f"unsprung_travel_{corner}_mm"][:THIN_FACTOR])
        # wheel speed is not a peak channel: thinned, but no extrema keys
        assert len(payload[f"wheel_speed_{corner}_rads"]) == math.ceil(n / THIN_FACTOR)
        assert f"wheel_speed_{corner}_rads_min" not in payload
        assert f"wheel_speed_{corner}_rads_max" not in payload


def test_peak_prefixes_cover_travel_and_velocity_only():
    assert PEAK_CHANNEL_PREFIXES == ("unsprung_travel_", "unsprung_velocity_")


def test_empty_record_yields_empty_lists():
    sim = RecordingLapSimulator()
    payload = thin_payload(sim.channels_payload())
    assert payload["channels_thinning"]["factor"] == THIN_FACTOR
    mins, maxs = bucket_extrema([])
    assert mins == [] and maxs == []
