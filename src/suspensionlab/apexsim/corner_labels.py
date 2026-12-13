"""Corner labels the run can actually support.

A corner label is a claim: this point on the map is that named corner. The labels on a reference track
are placed at declared fractions of the lap rather than derived from the geometry, so a label can land
somewhere the car is not slowing at all. Measured on the GT3 preset before this filter existed, the
Spa label "La Source" sat where the model was doing 180.8 km/h while the real corner is taken at about
44 km/h, and "Les Combes" sat at 278.2 km/h. A reader takes the number beside a corner name to belong
to that corner, so a label that names a corner the geometry does not have is worse than no label.

The rule is the smallest one that can be stated and checked: a label prints only when the run's own
speed profile dips within LABEL_WINDOW_M of it, by at least LABEL_DIP_FRACTION below the fastest point
within LABEL_CONTEXT_M of the same place.

- LABEL_WINDOW_M = 150 m. A corner's entry-to-exit span on these circuits is 200 to 400 m, so the apex
  is inside 150 m of the label if the label is on the corner at all; a window wide enough to reach the
  next corner would defeat the purpose.
- LABEL_DIP_FRACTION = 0.06. A named corner is a place the car slows for. An absolute speed floor would
  have been simpler and it is wrong: Copse and Becketts are real corners taken fast, and a 150 km/h
  floor withdraws them while keeping nothing extra.
  The value is a separation rather than a choice. Measured on all three reference circuits today, every
  corner the run actually has dips by 18 to 73 percent and every withdrawn label dips by 0.0 percent,
  so the band between 0 and 18 percent is empty and any number inside it gives the same answer on every
  circuit. 0.06 sits in the middle of that empty band on purpose: a threshold at the edge of the data
  would withdraw a real corner the first time one moved, and nothing would say so.
- A flat plateau is not a dip. On a top-speed straight every point is a local minimum by ``<=``, and
  the dip test is what separates that from a corner.

Nothing here derives a label position from the geometry - that is the real fix and it is not this one.
This removes the false claim today.
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

LABEL_WINDOW_M = 150.0
LABEL_DIP_FRACTION = 0.06
LABEL_CONTEXT_M = 300.0


def _local_minima(speed_ms: np.ndarray) -> np.ndarray:
    """Indices of the local minima of a cyclic speed profile."""
    v = np.asarray(speed_ms, dtype=float)
    if v.size < 3:
        return np.zeros(0, dtype=int)
    prev = np.roll(v, 1)
    nxt = np.roll(v, -1)
    return np.where((v <= prev) & (v <= nxt))[0]


def labels_the_run_supports(
    labels: Sequence[Dict[str, Any]],
    s_m: Sequence[float],
    speed_ms: Sequence[float],
    *,
    window_m: float = LABEL_WINDOW_M,
    dip_fraction: float = LABEL_DIP_FRACTION,
    context_m: float = LABEL_CONTEXT_M,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Split labels into the ones the run supports and the ones it does not.

    Returns ``(kept, dropped)``. A label is kept when a local minimum of ``speed_ms`` lies within
    ``window_m`` of its ``s_m`` and that minimum is at least ``dip_fraction`` below the fastest point
    within ``context_m`` of the same place.
    """
    s = np.asarray(s_m, dtype=float)
    v = np.asarray(speed_ms, dtype=float) * 3.6
    if s.size == 0 or v.size == 0 or s.size != v.size:
        return [], list(labels)
    minima = _local_minima(v)
    if minima.size == 0:
        return [], list(labels)
    kept: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    for label in labels:
        at = float(label.get("s_m", 0.0))
        near = minima[np.abs(s[minima] - at) <= window_m]
        context = np.abs(s - at) <= context_m
        if near.size and context.any():
            slowest = float(v[near].min())
            fastest = float(v[context].max())
            if fastest > 0.0 and (fastest - slowest) / fastest >= dip_fraction:
                kept.append(dict(label))
                continue
        dropped.append(dict(label))
    return kept, dropped
