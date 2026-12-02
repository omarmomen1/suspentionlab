"""
physics/trace_decimation.py
===========================
Aligned, extrema-preserving decimation for solver time traces.

Why this module exists
----------------------
The frozen v1 physics entry points (quarter_car.py, half_car.py, full_car.py —
see pre_phase4_3_hashes.json) downsample every returned time trace with a plain
uniform stride ``trace[::step]`` capped at ~2000 points. Two problems follow:

1. The budget is fixed, so the *effective* sample rate is 2000 / duration. On a
   30 s run that is ~67 Hz, which gives wheel-hop content (10-15 Hz) only 4-6
   points per cycle. Phase plots (damper work loops, force-velocity clouds,
   phase portraits) render as coarse polygons instead of smooth loops.
2. Uniform stride aliases: it can skip every extremum, so peaks in damper
   velocity, suspension travel and tire load are lost or shifted.

This module provides the shared replacement used by the wrapper pipelines in
``physics/trace_pipelines.py``:

* ``trace_point_budget`` — duration-aware point budget so the effective sample
  rate never drops below a floor (default 100 Hz) up to a hard payload cap.
* ``aligned_decimation_indices`` — bucketed first/min/max/last index selection
  computed from one or more reference channels and applied *identically* to
  every channel of a run, so x/y correspondence for phase plots is preserved.

The frozen files are not edited; the hash guard in
tests/test_phase4_3_historical_backfill.py keeps verifying them.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np

# Hard ceiling on returned points per channel, independent of duration, to keep
# JSON payloads bounded (full-car returns ~25 channels).
MAX_TRACE_POINTS = 8000

# Effective sample-rate floor after decimation. Wheel hop lives at 10-15 Hz and
# a phase loop needs ~20+ points per cycle to render smooth, so the floor is
# 250 Hz (>= 16 points/cycle at 15 Hz) with extrema preservation on top to keep
# loop amplitudes exact at the turning points.
MIN_EFFECTIVE_HZ = 250.0

# Legacy budget used by the frozen pipelines; kept as the floor for short runs
# so short-run responses stay byte-identical in size to what clients already
# handle.
BASE_TRACE_POINTS = 2000


def trace_point_budget(
    n: int,
    duration_s: float,
    *,
    base: int = BASE_TRACE_POINTS,
    min_effective_hz: float = MIN_EFFECTIVE_HZ,
    cap: int = MAX_TRACE_POINTS,
) -> int:
    """Point budget for one returned trace of ``n`` samples over ``duration_s``.

    Returns ``min(n, max(base, ceil(duration * min_hz)), cap)``. Never returns
    less than 1 when ``n`` >= 1.
    """
    n = int(n)
    if n <= 1:
        return max(n, 0)
    target = max(int(base), int(math.ceil(float(duration_s) * float(min_effective_hz))))
    return max(1, min(n, target, int(cap)))


def aligned_decimation_indices(n: int, target: int, *reference_signals: Optional[np.ndarray]) -> np.ndarray:
    """Sorted unique sample indices that thin ``n`` points to about ``target``.

    Each bucket contributes its first and last sample plus, for every reference
    signal, the bucket's argmin and argmax. Indices are shared across all
    channels of a run, so paired data (displacement/force for work loops,
    velocity/force for FV clouds) keeps exact point correspondence.

    Reference signals should be the channels with the sharpest physical content
    (e.g. relative damper velocity, body acceleration). Signals whose length
    differs from ``n`` are ignored. With no usable references this degrades to
    a uniform stride that still keeps both endpoints.
    """
    n = int(n)
    if n <= 0:
        return np.arange(0, dtype=int)
    target = int(target)
    if target < 4 or n <= target:
        return np.arange(n, dtype=int)

    refs = []
    for r in reference_signals:
        if r is None:
            continue
        arr = np.asarray(r, dtype=float)
        if arr.shape == (n,) and np.any(np.isfinite(arr)):
            refs.append(np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0))

    # Budget buckets so the *delivered* (unique) count lands near target: each
    # bucket yields its first and last index, and each reference adds up to two
    # extrema; on smooth periodic signals most extrema are distinct, so each
    # reference adds ~1/4 to the dedup-adjusted divisor is too pessimistic --
    # measured delivery at 2 + 0.25 per reference lands within ~5% of target.
    n_buckets = max(1, int(target / (2 + 0.25 * len(refs))))
    edges = np.linspace(0, n, n_buckets + 1).astype(int)

    idx = [0]
    for b in range(n_buckets):
        s, e = int(edges[b]), int(edges[b + 1])
        if e <= s:
            continue
        idx.append(s)
        for r in refs:
            seg = r[s:e]
            idx.append(s + int(np.argmin(seg)))
            idx.append(s + int(np.argmax(seg)))
        idx.append(e - 1)
    idx.append(n - 1)
    return np.unique(np.asarray(idx, dtype=int))


# Window at the end of a run that is returned at full solver rate so phase
# plots (work loops, FV loops) render the final steady cycles at full
# resolution instead of a decimated polygon.
DENSE_TAIL_S = 2.0


def decimation_indices_with_tail(
    n: int,
    target: int,
    solver_dt_s: float,
    *reference_signals: Optional[np.ndarray],
    dense_tail_s: float = DENSE_TAIL_S,
) -> np.ndarray:
    """Aligned decimation indices plus a full-rate dense tail.

    The last ``dense_tail_s`` seconds of the run are included at every solver
    sample; the earlier part uses ``aligned_decimation_indices`` with the
    remaining budget. Consumers can then render phase plots from the tail at
    solver rate while the overview stays bounded.
    """
    n = int(n)
    if n <= 0:
        return np.arange(0, dtype=int)
    if solver_dt_s <= 0:
        return aligned_decimation_indices(n, target, *reference_signals)
    tail_n = min(n, int(round(float(dense_tail_s) / float(solver_dt_s))))
    overview = aligned_decimation_indices(n, max(4, int(target) - tail_n), *reference_signals)
    tail = np.arange(n - tail_n, n, dtype=int)
    return np.union1d(overview, tail)


def take_aligned(channel, idx: np.ndarray):
    """Apply shared decimation indices to one channel.

    Accepts lists or ndarrays (numeric or string, e.g. contact-state labels) and
    returns an ndarray of the same length as ``idx``. Empty inputs pass through
    unchanged so optional channels stay empty instead of becoming arrays.
    """
    arr = np.asarray(channel)
    if arr.size == 0:
        return channel
    return arr[idx]
