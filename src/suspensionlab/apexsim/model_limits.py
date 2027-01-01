"""What the ApexSim lap reports about ride height, and what the aero model can say about it.

This module holds no limit of its own. The numbers it reports come from the run: the ride heights
the lap engine computed (an assumed static datum minus suspension travel, ``lap_engine.py:790-795``)
and the bump-stop margin the same run carries (``:796``). The datum and its provenance are read from
the vehicle manifest the run was given, so a preset that changes its assumption changes this notice
without anyone editing a sentence.

That matters because the aero this module sits beside has two shapes and neither carries a floor this
module could quote. On the default path the lap engine reads one fixed lift-area coefficient per axle
(``aero_cla_front_m2`` / ``aero_cla_rear_m2``) and multiplies it by dynamic pressure, so there is no
ride-height dependence to bound. When the manifest supplies a ride-height aero map the engine does
evaluate it (``lap_engine.py:403``) and refuses the run when the converged ride heights leave the grid
(``lap_engine.py:950-953``), but the grid is the map's own and arrives with the run. The earlier
version of this module quoted the 14-DOF map's 20 mm floor and its 30 mm datum; both belonged to a
different model and neither is used now.

So the honest statement this module supports is: these are the heights the lap ran at, the datum
behind them is an assumption, the aero number responds to them only when the manifest supplied a
map, and the bump-stop margin is the one quantity on this surface that is measured and that changes
with ride height.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

#: Corner order of ``LapResult.ride_heights`` and ``LapResult.bumpstop_margin``.
CORNERS = ("FL", "FR", "RL", "RR")

#: The manifest quantity the static front datum comes from.
FRONT_DATUM_QUANTITY = "ride_height_front_m"

__all__ = ["CORNERS", "FRONT_DATUM_QUANTITY", "aero_model_range_report"]


def _front_ride(result: Any) -> Dict[str, Any]:
    ride_heights = np.asarray(getattr(result, "ride_heights", np.zeros((4, 0))), dtype=float)
    if ride_heights.size == 0 or ride_heights.shape[0] < 2:
        return {"samples": 0, "lowest_m": None, "lowest_corner": None}
    rows = [np.asarray(ride_heights[k], dtype=float) for k in (0, 1)]
    finite = [r[np.isfinite(r)] for r in rows]
    if not any(r.size for r in finite):
        return {"samples": 0, "lowest_m": None, "lowest_corner": None}
    samples = int(sum(r.size for r in finite))
    lowest_m = None
    lowest_corner = None
    for corner, row in zip(("FL", "FR"), finite):
        if row.size == 0:
            continue
        value = float(np.min(row))
        if lowest_m is None or value < lowest_m:
            lowest_m, lowest_corner = value, corner
    return {"samples": samples, "lowest_m": lowest_m, "lowest_corner": lowest_corner}


def _bump(result: Any) -> Dict[str, Any]:
    margin = np.asarray(getattr(result, "bumpstop_margin", np.zeros((4, 0))), dtype=float)
    if margin.size == 0:
        return {"corners_total": 0, "corners_exhausted": 0, "smallest_m": None, "smallest_corner": None}
    smallest_m = None
    smallest_corner = None
    exhausted = 0
    total = 0
    for k, corner in enumerate(CORNERS):
        if k >= margin.shape[0]:
            break
        row = np.asarray(margin[k], dtype=float)
        row = row[np.isfinite(row)]
        if row.size == 0:
            continue
        total += 1
        value = float(np.min(row))
        if value <= 0.0:
            exhausted += 1
        if smallest_m is None or value < smallest_m:
            smallest_m, smallest_corner = value, corner
    return {
        "corners_total": total,
        "corners_exhausted": exhausted,
        "smallest_m": smallest_m,
        "smallest_corner": smallest_corner,
    }


def _datum(manifest: Optional[Any]) -> Dict[str, Any]:
    """The static front datum the run used, with the manifest's own provenance for it."""
    if manifest is None:
        return {"value_m": None, "is_assumed": False, "provenance": None, "reason": None}
    try:
        quantity = manifest.require(FRONT_DATUM_QUANTITY)
    except Exception:
        return {"value_m": None, "is_assumed": False, "provenance": None, "reason": None}
    provenance = str(getattr(quantity, "provenance", "") or "")
    return {
        "value_m": float(getattr(quantity, "value", 0.0)),
        "is_assumed": "ASSUMED" in provenance.upper(),
        "provenance": provenance or None,
        "reason": str(getattr(quantity, "reason", "") or "") or None,
    }


def aero_model_range_report(result: Any, manifest: Optional[Any] = None) -> Dict[str, Any]:
    """What this lap's ride heights were, and what the aero model can and cannot say about them."""
    return {
        "front": _front_ride(result),
        "bump": _bump(result),
        "datum": _datum(manifest),
        "note": (
            "The ride heights are the lap engine's own: the manifest's static datum minus "
            "suspension travel. The aero on this path is a fixed lift-area coefficient per axle "
            "with no ride-height dependence, so it cannot respond to these heights."
        ),
    }
