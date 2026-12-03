"""Wire shaping for the 14-DOF lap channels.

This module sits in the API layer on purpose: it only reshapes a copy of the
channels the recording simulator already produced. The physics package is not
involved, so no solver equation, state or trajectory can change here.

The record stays at the lap loop's own 100 Hz. Only the serialised copy is
thinned: every THIN_FACTOR-th sample is kept (20 Hz from 100 Hz), and for the
channels a page marks peaks on, each kept sample carries the exact minimum and
maximum of its bucket, so a spike between kept samples is still reported
exactly. THIN_META travels in the payload and says all of this.
"""

from __future__ import annotations

from typing import Any, Dict

from suspensionlab.physics.dynamic_lap_telemetry import LOG_DECIMATION

THIN_FACTOR = 5
PEAK_CHANNEL_PREFIXES = ("unsprung_travel_", "unsprung_velocity_")
THIN_META = {
    "source_hz": 1000.0 / LOG_DECIMATION,  # the lap loop logs every LOG_DECIMATION-th 1 kHz step
    "kept_hz": 100.0 / THIN_FACTOR,
    "factor": THIN_FACTOR,
    "alignment": "kept sample k is record sample factor*k; bucket k covers record samples factor*k .. factor*k+factor-1",
    "peaks": "<channel>_min / <channel>_max are the exact per-bucket extrema of the 100 Hz record, never resampled",
}


def bucket_extrema(values: Any, factor: int = THIN_FACTOR) -> tuple:
    """Exact per-bucket (min, max) over consecutive runs of `factor` samples.

    len of each output is ceil(len(values) / factor), and bucket k lines up with
    kept sample k of values[::factor], so a page can mark the true peak on the
    thinned trace without ever seeing the full-rate record.
    """
    seq = list(values)
    mins = [min(seq[i : i + factor]) for i in range(0, len(seq), factor)]
    maxs = [max(seq[i : i + factor]) for i in range(0, len(seq), factor)]
    return mins, maxs


def thin_channel(values: Any, factor: int = THIN_FACTOR) -> tuple:
    """The on-the-wire form of one channel: kept samples plus exact bucket extrema."""
    seq = list(values)
    kept = seq[::factor]
    mins, maxs = bucket_extrema(seq, factor)
    return kept, mins, maxs


def thin_payload(channels: Dict[str, Any]) -> Dict[str, Any]:
    """Thin a RecordingLapSimulator.channels_payload() dict for the wire.

    Every channel is kept at 100 / THIN_FACTOR Hz. Channels under
    PEAK_CHANNEL_PREFIXES also carry exact per-bucket ``_min`` / ``_max``
    arrays. ``channels_thinning`` documents the transform.
    """
    out: Dict[str, Any] = {}
    for key, values in channels.items():
        kept, mins, maxs = thin_channel(values)
        out[key] = kept
        if key.startswith(PEAK_CHANNEL_PREFIXES):
            out[f"{key}_min"] = mins
            out[f"{key}_max"] = maxs
    out["channels_thinning"] = dict(THIN_META)
    return out
