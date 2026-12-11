"""Ride-height limits of the ApexSim aero model, and where each one comes from.

These are limits of the model, not measurements of a car. ApexSim carries one fixed lift
coefficient per axle and no ride-height dependence unless a caller supplies an aero map, and it
ships none. Below the floor recorded here the model's own assumptions are unsupported: the affine
downforce slope it was built around has no stall, no aerodynamic choke and no plank contact.

Provenance, such as it is:

* ``docs/physics_validity_contract.md`` states the front assumption as "Front ride height >=
  20.0 mm (aerodynamic stall not modeled below 20 mm)".
* ``docs/physics_error_register.md``, the "Aero & Platform Coupling" row, is the only recorded
  justification for the 20 mm figure, and its evidence grade is "Measured against numerical
  simulation & Inferred from model structure": the measurement is a numerical experiment on this
  model, not a wind-tunnel result. No car and no dataset is cited for it anywhere.

What this module does not do: it does not treat the floor as a measured stall point, and it does
not move the model's static datum. The datum is an assumption and is reported as one.
"""

from __future__ import annotations

from typing import Any, Dict, Sequence, Tuple

import numpy as np

#: Front ride-height warning cutoff [m], used only for the Studio disclosure.
#: The stricter value in the error register, without changing the solver.
FRONT_RIDE_WARNING_CUTOFF_M = 0.025

#: Rear ride height [m] below which this model's aero assumptions are unsupported.
REAR_RIDE_FLOOR_M = 0.025

#: Corner order of ``LapResult.ride_heights``.
CORNERS: Tuple[str, ...] = ("FL", "FR", "RL", "RR")

#: The static front datum the model assumes, and the only car this repository is tied to.
ASSUMED_STATIC_FRONT_DATUM_MM = 30.0
MEASURED_CAR = "2017 Golf VII GTI Performance (Mk7)"
PUBLISHED_MIN_GROUND_CLEARANCE_MM = 128.0

__all__ = [
    "FRONT_RIDE_WARNING_CUTOFF_M",
    "REAR_RIDE_FLOOR_M",
    "CORNERS",
    "ASSUMED_STATIC_FRONT_DATUM_MM",
    "MEASURED_CAR",
    "PUBLISHED_MIN_GROUND_CLEARANCE_MM",
    "aero_model_range_report",
]


def _axle_range_report(
    ride_heights: np.ndarray,
    axles: Sequence[str],
    cutoff_m: float,
) -> Dict[str, Any]:
    """Count the samples of the named corners that sit below the cutoff, and find the lowest."""
    rows = []
    for corner in axles:
        if corner not in CORNERS:
            continue
        row = np.asarray(ride_heights[CORNERS.index(corner)], dtype=float)
        if row.size == 0:
            continue
        finite = np.isfinite(row)
        if not bool(finite.any()):
            continue
        below = row[finite] < cutoff_m
        lowest_index = int(np.argmin(np.where(finite, row, np.inf)))
        rows.append(
            {
                "corner": corner,
                "samples": int(finite.sum()),
                "below": int(below.sum()),
                "lowest_m": float(row[lowest_index]),
            }
        )
    if not rows:
        return {
            "floor_m": float(cutoff_m),
            "below_floor": False,
            "corner_samples_below": 0,
            "corner_samples": 0,
            "lowest_m": None,
            "lowest_corner": None,
        }
    below_total = sum(r["below"] for r in rows)
    samples_total = sum(r["samples"] for r in rows)
    lowest = min(rows, key=lambda r: r["lowest_m"])
    return {
        "floor_m": float(cutoff_m),
        "below_floor": bool(below_total > 0),
        "corner_samples_below": int(below_total),
        "corner_samples": int(samples_total),
        "lowest_m": float(lowest["lowest_m"]),
        "lowest_corner": str(lowest["corner"]),
    }


def aero_model_range_report(result: Any) -> Dict[str, Any]:
    """Where a lap left the ride-height range the aero model was set up for.

    Reads the ride heights the result already carries. It changes no solver input and no
    coefficient: it is a statement about the model, produced from the run that used it.
    """
    ride_heights = np.asarray(getattr(result, "ride_heights", np.zeros((4, 0))), dtype=float)
    return {
        "front": _axle_range_report(ride_heights, ("FL", "FR"), FRONT_RIDE_WARNING_CUTOFF_M),
        "rear": _axle_range_report(ride_heights, ("RL", "RR"), REAR_RIDE_FLOOR_M),
        "assumed_static_front_datum_mm": ASSUMED_STATIC_FRONT_DATUM_MM,
        "measured_car": MEASURED_CAR,
        "published_min_ground_clearance_mm": PUBLISHED_MIN_GROUND_CLEARANCE_MM,
        "note": (
            "The floor is the model's own assumption, recorded in the error register as a "
            "numerical experiment on this model. It is not a measured stall point."
        ),
    }
