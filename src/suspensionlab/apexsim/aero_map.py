"""Ride-height aero map evaluation for the ApexSim lap engine (wave 27).

Bilinear interpolation of a caller-supplied map. ``clamp=True`` is for the solver's
iteration only; the engine checks the converged ride heights against the map and
refuses the run if they sit outside it. Nothing here supplies a coefficient.
"""
from __future__ import annotations

from typing import Tuple

import numpy as np

from suspensionlab.apexsim.truth_registry import AeroMapSpec


class AeroMapRangeError(ValueError):
    """A ride height lies outside the supplied map."""


def _locate(axis: np.ndarray, v: float, clamp: bool) -> Tuple[int, float]:
    if v < axis[0] or v > axis[-1]:
        if not clamp:
            raise AeroMapRangeError(
                f"ride height {v * 1000.0:.2f} mm is outside the map range "
                f"{axis[0] * 1000.0:.2f} to {axis[-1] * 1000.0:.2f} mm"
            )
        v = float(min(max(v, axis[0]), axis[-1]))
    i = int(np.searchsorted(axis, v, side="right") - 1)
    i = min(max(i, 0), len(axis) - 2)
    return i, (v - axis[i]) / (axis[i + 1] - axis[i])


class AeroMapEvaluator:
    def __init__(self, spec: AeroMapSpec) -> None:
        self.spec = spec
        self.xs = np.asarray(spec.ride_front_m, dtype=float)
        self.ys = np.asarray(spec.ride_rear_m, dtype=float)
        self.cla_f = np.asarray(spec.cla_front_m2, dtype=float)
        self.cla_r = np.asarray(spec.cla_rear_m2, dtype=float)

    @staticmethod
    def _bilinear(grid: np.ndarray, i: int, tx: float, j: int, ty: float) -> float:
        return float(
            grid[i, j] * (1 - tx) * (1 - ty)
            + grid[i + 1, j] * tx * (1 - ty)
            + grid[i, j + 1] * (1 - tx) * ty
            + grid[i + 1, j + 1] * tx * ty
        )

    def cla(self, ride_front_m: float, ride_rear_m: float, clamp: bool = False) -> Tuple[float, float]:
        i, tx = _locate(self.xs, ride_front_m, clamp)
        j, ty = _locate(self.ys, ride_rear_m, clamp)
        return self._bilinear(self.cla_f, i, tx, j, ty), self._bilinear(self.cla_r, i, tx, j, ty)

    def check_inside(self, ride_front_m: np.ndarray, ride_rear_m: np.ndarray) -> None:
        for axis, vals in ((self.xs, ride_front_m), (self.ys, ride_rear_m)):
            lo, hi = float(np.min(vals)), float(np.max(vals))
            if lo < axis[0] or hi > axis[-1]:
                raise AeroMapRangeError(
                    f"converged ride height {lo * 1000.0:.2f} to {hi * 1000.0:.2f} mm leaves the map range "
                    f"{axis[0] * 1000.0:.2f} to {axis[-1] * 1000.0:.2f} mm; the run is refused, not extrapolated"
                )
