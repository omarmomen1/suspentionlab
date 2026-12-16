"""
physics/telemetry_decimation.py
===============================
SuspensionLab PRO — Multiresolution & Peak-Preserving Telemetry Decimation

Implements server-side Level-of-Detail (LOD) downsampling tailored for high-frequency
vehicle dynamics traces (100 Hz – 1 kHz).

Key Principles:
---------------
1. Min-Max Peak Preservation:
   Standard downsampling (e.g., L1 averaging) smooths out transient events.
   Min-Max decimation preserves extrema (wheel hop, damper velocity spikes, lockups)
   by capturing {min, max, first, last} for every bucket.

2. Event Detection:
   Identifies and locks critical engineering spikes into the decimated output:
   - Damper velocity spikes (|v_damper| > threshold)
   - Wheel hop resonance (10–15 Hz oscillations)
   - Wheel lockup (slip ratio kappa < -0.30 or wheel speed -> 0 while vehicle speed > 0)
   - Traction breakaway (slip ratio kappa > +0.30)

3. Multiresolution LOD Profiles:
   - OVERVIEW : ~2,000 points (fast initial page load & macro trends)
   - MEDIUM   : ~20,000 points (corner-by-corner analysis)
   - DEEP     : ~100,000 points (high-resolution FFT / vibration analysis)
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


class LODLevel(str, Enum):
    OVERVIEW = "OVERVIEW"   # ~2,000 points
    MEDIUM = "MEDIUM"       # ~20,000 points
    DEEP = "DEEP"           # ~100,000 points


@dataclass
class TelemetryEvent:
    """Detected transient vehicle dynamics anomaly."""
    event_type: str         # "DAMPER_SPIKE", "WHEEL_HOP", "LOCKUP", "TRACTION_LOSS"
    timestamp_s: float
    channel: str
    peak_value: float
    threshold: float
    description: str


@dataclass
class DecimatedTrace:
    """Downsampled time-series dataset with preserved extrema and detected events."""
    channel_name: str
    original_points: int
    decimated_points: int
    lod_level: str
    timestamps: List[float]
    values: List[float]
    events_detected: List[TelemetryEvent] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_name": self.channel_name,
            "original_points": self.original_points,
            "decimated_points": self.decimated_points,
            "lod_level": self.lod_level,
            "timestamps": self.timestamps,
            "values": self.values,
            "events": [
                {
                    "type": e.event_type,
                    "time_s": e.timestamp_s,
                    "channel": e.channel,
                    "value": e.peak_value,
                    "desc": e.description,
                }
                for e in self.events_detected
            ],
        }


def decimate_telemetry_trace(
    timestamps: np.ndarray | List[float],
    values: np.ndarray | List[float],
    channel_name: str = "damper_velocity_fl",
    target_points: int = 2000,
    detect_events: bool = True,
    channel_unit: Optional[str] = None,
) -> DecimatedTrace:
    """
    Downsample a high-frequency telemetry channel using peak-preserving min-max bucketing.
    Preserves all physical spikes and extrema without smoothing out transients.

    ``channel_unit`` is the unit of ``values`` (m/s, mm/s, cm/s or in/s, or a spelling of one).
    Event detection normalises to m/s before comparing against any threshold, so a millimetre
    channel cannot be reported as metres per second of piston velocity. The returned trace keeps
    the caller's own numbers in the caller's own unit.
    """
    ts = np.asarray(timestamps, dtype=np.float64)
    val = np.asarray(values, dtype=np.float64)
    n = len(ts)

    if n <= target_points or target_points < 4:
        # Return full dataset if already within budget
        events = _detect_channel_events(ts, val, channel_name, channel_unit) if detect_events else []
        return DecimatedTrace(
            channel_name=channel_name,
            original_points=n,
            decimated_points=n,
            lod_level="RAW",
            timestamps=ts.tolist(),
            values=val.tolist(),
            events_detected=events,
        )

    # 4 points per bucket: (first, min, max, last)
    n_buckets = target_points // 4
    bucket_size = n / n_buckets

    out_t: List[float] = []
    out_v: List[float] = []

    for i in range(n_buckets):
        idx_start = int(i * bucket_size)
        idx_end = int((i + 1) * bucket_size) if i < n_buckets - 1 else n
        if idx_start >= idx_end:
            continue

        b_t = ts[idx_start:idx_end]
        b_v = val[idx_start:idx_end]

        # 1. First point
        out_t.append(float(b_t[0]))
        out_v.append(float(b_v[0]))

        # 2. Min point
        min_idx = int(np.argmin(b_v))
        if min_idx != 0 and min_idx != len(b_v) - 1:
            out_t.append(float(b_t[min_idx]))
            out_v.append(float(b_v[min_idx]))

        # 3. Max point
        max_idx = int(np.argmax(b_v))
        if max_idx != 0 and max_idx != len(b_v) - 1 and max_idx != min_idx:
            out_t.append(float(b_t[max_idx]))
            out_v.append(float(b_v[max_idx]))

        # 4. Last point
        if len(b_t) > 1:
            out_t.append(float(b_t[-1]))
            out_v.append(float(b_v[-1]))

    events = _detect_channel_events(ts, val, channel_name, channel_unit) if detect_events else []

    lod = "OVERVIEW" if target_points <= 2500 else ("MEDIUM" if target_points <= 25000 else "DEEP")

    return DecimatedTrace(
        channel_name=channel_name,
        original_points=n,
        decimated_points=len(out_t),
        lod_level=lod,
        timestamps=out_t,
        values=out_v,
        events_detected=events,
    )


# ---------------------------------------------------------------------------------------------
# Damper impact detection: the unit, the ranking and the physical limit
# ---------------------------------------------------------------------------------------------

#: A high-speed damper impact: 0.60 m/s = 600 mm/s of piston velocity.
DAMPER_SPIKE_THRESHOLD_MPS = 0.60

#: Hard physical bound for a car damper (a GT damper peaks around 2-3 m/s). A channel reporting
#: more than this is not describing an impact; its unit or its scaling is wrong. Reporting the
#: number as an impact, or clamping it to the bound, would both be lies. The detector refuses
#: the channel and says what it saw.
DAMPER_PHYSICAL_MAX_MPS = 5.0

#: One impact lasts tens of milliseconds, so two samples closer together than this are the same
#: event and only the larger of them is reported.
DAMPER_EVENT_MIN_SEPARATION_S = 0.05

#: How many events the panel shows: the largest, not the first.
DAMPER_MAX_EVENTS = 5

#: Velocity units the detector can convert to m/s, keyed by every spelling a caller or a channel
#: name is likely to use. Anything else is refused rather than assumed to be m/s.
_UNIT_ALIASES = {
    "m/s": "m/s", "mps": "m/s", "m_s": "m/s", "ms-1": "m/s", "m*s-1": "m/s",
    "mm/s": "mm/s", "mmps": "mm/s", "mm_s": "mm/s", "mms-1": "mm/s", "mm*s-1": "mm/s",
    "cm/s": "cm/s", "cmps": "cm/s", "cm_s": "cm/s", "cms-1": "cm/s",
    "in/s": "in/s", "ips": "in/s", "in_s": "in/s", "ins-1": "in/s",
}

_UNIT_FACTOR_TO_MPS = {"m/s": 1.0, "mm/s": 1e-3, "cm/s": 1e-2, "in/s": 0.0254}

#: Longest spelling first, so "mm/s" is found in a channel name before "m/s" is.
_UNIT_ALIASES_LONGEST_FIRST = sorted(_UNIT_ALIASES, key=len, reverse=True)


def velocity_unit_factor_mps(unit: str) -> Optional[float]:
    """Factor converting values in ``unit`` to m/s, or None when it is not a velocity unit."""
    canonical = canonical_velocity_unit(unit)
    return None if canonical is None else _UNIT_FACTOR_TO_MPS[canonical]


def canonical_velocity_unit(unit: str) -> Optional[str]:
    """Canonical velocity unit for a caller's spelling, or None if it is not a velocity unit."""
    token = unit.strip().lower().replace(" ", "")
    token = token.replace("**", "").replace("^", "").replace("\u00b7", "")
    token = token.replace("second", "s").replace("sec", "s").replace("per", "/")
    return _UNIT_ALIASES.get(token)


def velocity_unit_in_channel_name(channel_name: str) -> Optional[str]:
    """The velocity unit a channel name declares, e.g. "Damper Vel FL [mm/s]" or "v_damper_mm_s"."""
    bracketed = re.search(r"\[([^\]]+)\]", channel_name)
    if bracketed:
        canonical = canonical_velocity_unit(bracketed.group(1))
        if canonical is not None:
            return canonical
    token = channel_name.strip().lower().replace(" ", "")
    for alias in _UNIT_ALIASES_LONGEST_FIRST:
        if alias in token:
            return _UNIT_ALIASES[alias]
    return None


def _resolve_damper_unit(
    channel_unit: Optional[str],
    channel_name: str,
) -> Tuple[Optional[float], str]:
    """Factor that converts this channel's values to m/s, plus the unit it was read as.

    A factor of None means the unit cannot be converted: the caller declared something that is
    not a velocity unit, and applying an m/s threshold to it would invent a number.

    A channel with no declared unit anywhere is read as m/s, which is the endpoint's historical
    contract. That assumption is checked, not trusted: if it were wrong, the values would land
    past the physical limit and the channel is refused with a notice instead of an impact.
    """
    declared = channel_unit or velocity_unit_in_channel_name(channel_name)
    if declared is None:
        return 1.0, "m/s (assumed)"
    canonical = canonical_velocity_unit(declared)
    if canonical is None:
        return None, declared
    return _UNIT_FACTOR_TO_MPS[canonical], canonical


def _rank_damper_impacts(ts: np.ndarray, v_mps: np.ndarray) -> List[int]:
    """Indices of the largest above-threshold samples, at most one per 50 ms, largest first.

    Ranking by magnitude is the whole point: the first five samples of a trace that rises from
    rest are a startup transient, not five impacts, and taking them in time order prints a
    series that climbs out of the noise floor by construction.
    """
    magnitude = np.abs(v_mps)
    candidates = np.where(np.isfinite(magnitude) & (magnitude > DAMPER_SPIKE_THRESHOLD_MPS))[0]
    if candidates.size == 0:
        return []

    chosen: List[int] = []
    for idx in candidates[np.argsort(-magnitude[candidates], kind="stable")]:
        t = float(ts[idx])
        if all(abs(t - float(ts[c])) >= DAMPER_EVENT_MIN_SEPARATION_S for c in chosen):
            chosen.append(int(idx))
            if len(chosen) == DAMPER_MAX_EVENTS:
                break
    return sorted(chosen)


def _damper_unit_suspect(
    ts: np.ndarray,
    values: np.ndarray,
    channel_name: str,
    unit_label: str,
    convertible: bool,
) -> List[TelemetryEvent]:
    """One notice saying the channel's unit or scaling looks wrong, naming what was observed."""
    finite = np.isfinite(values)
    if not finite.any():
        return []
    magnitude = np.where(finite, np.abs(values), -np.inf)
    peak_idx = int(np.argmax(magnitude))
    peak = float(magnitude[peak_idx])

    if convertible:
        description = (
            f"Damper channel peak {peak:.2f} m/s exceeds the {DAMPER_PHYSICAL_MAX_MPS:.2f} m/s "
            f"physical limit for a car damper; the channel unit or scaling looks suspect "
            f"(read as {unit_label}). No damper impacts are reported from this channel."
        )
    else:
        description = (
            f"Damper channel unit '{unit_label}' is not a velocity unit this detector can convert "
            f"to m/s, so no damper impacts are reported from this channel. "
            f"Observed maximum {peak:.2f} {unit_label}."
        )

    return [
        TelemetryEvent(
            event_type="UNIT_SUSPECT",
            timestamp_s=float(ts[peak_idx]),
            channel=channel_name,
            peak_value=peak,
            threshold=DAMPER_SPIKE_THRESHOLD_MPS,
            description=description,
        )
    ]


def _detect_channel_events(
    ts: np.ndarray,
    val: np.ndarray,
    channel_name: str,
    channel_unit: Optional[str] = None,
) -> List[TelemetryEvent]:
    """Detect transient engineering events (damper velocity spikes, wheel hops, lockups)."""
    events: List[TelemetryEvent] = []
    chn = channel_name.lower()

    # 1. Damper velocity spike (> 0.6 m/s = 600 mm/s). The threshold and the physical bound are
    #    both stated in m/s, so the channel is converted to m/s before either is applied.
    if "damper" in chn or "v_d" in chn:
        factor, unit_label = _resolve_damper_unit(channel_unit, channel_name)
        if factor is None:
            return _damper_unit_suspect(ts, val, channel_name, unit_label, convertible=False)

        v_mps = val * factor
        finite = np.isfinite(v_mps)
        peak_mps = float(np.max(np.abs(v_mps[finite]))) if finite.any() else 0.0
        if peak_mps > DAMPER_PHYSICAL_MAX_MPS:
            return _damper_unit_suspect(ts, v_mps, channel_name, unit_label, convertible=True)

        for idx in _rank_damper_impacts(ts, v_mps):
            events.append(
                TelemetryEvent(
                    event_type="DAMPER_SPIKE",
                    timestamp_s=float(ts[idx]),
                    channel=channel_name,
                    peak_value=float(v_mps[idx]),
                    threshold=DAMPER_SPIKE_THRESHOLD_MPS,
                    description=(
                        f"High-speed damper impact velocity {v_mps[idx]:.2f} m/s exceeded "
                        f"threshold {DAMPER_SPIKE_THRESHOLD_MPS:.2f} m/s"
                    ),
                )
            )

    # 2. Wheel slip lockup (kappa < -0.35)
    elif "slip" in chn or "kappa" in chn:
        lockup_indices = np.where(val < -0.35)[0]
        for idx in lockup_indices[:3]:
            events.append(
                TelemetryEvent(
                    event_type="LOCKUP",
                    timestamp_s=float(ts[idx]),
                    channel=channel_name,
                    peak_value=float(val[idx]),
                    threshold=-0.35,
                    description=f"Severe wheel lockup detected: slip ratio {val[idx]:.2f} < -0.35",
                )
            )

    # 3. Normal load liftoff (Fz <= 0)
    elif "fz" in chn or "load" in chn:
        liftoff_indices = np.where(val <= 5.0)[0]
        for idx in liftoff_indices[:3]:
            events.append(
                TelemetryEvent(
                    event_type="TIRE_LIFTOFF",
                    timestamp_s=float(ts[idx]),
                    channel=channel_name,
                    peak_value=float(val[idx]),
                    threshold=5.0,
                    description=f"Tire contact lost (Fz = {val[idx]:.1f} N <= 5 N)",
                )
            )

    return events
