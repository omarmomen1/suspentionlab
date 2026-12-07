"""Bounded handling diagram: physical limit enforcement around the frozen sweep.

The frozen ``compute_handling_diagram`` (handling_analysis.py, one of the 81
hash-locked v1 physics files) sweeps lateral acceleration until BOTH axles
saturate. Beyond the FIRST axle saturation no steady-state equilibrium exists;
the extra points carry slip angles clipped at their tire-force peaks, which
collapses the computed steering angle toward the Ackermann value - visible as
a spurious drop-back hook at the end of the steering-vs-Ay chart - and makes
ay_peak_g the both-axles-saturated sweep point rather than the true limit.

The frozen file cannot be edited, so this module wraps it: it calls the frozen
sweep unchanged, then truncates the point list immediately after the first
axle-saturated point (which the frozen code flags in each point's ``state``)
and recomputes ay_peak_g from the truncated list. The result is identical to
breaking the sweep at first saturation.

ay_peak_g is then located between the last unsaturated sweep point and the first
saturated one by bisection, using the frozen sweep itself as the saturation test
(a two-point sweep 0..X evaluates the frozen per-point physics at X exactly). A
sweep point is a grid value (1.30 G over 40 points is 0.0333 G per step), so
reporting the grid point made peak grip take only a handful of values and hide any
setup change smaller than a step.
"""

from typing import Any, Dict

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams

_SATURATED_STATES = ("FRONT_SATURATED", "REAR_SATURATED")

# Bisection stops when the bracket is narrower than this (g). 1e-5 g is far below the
# 3-decimal rounding of ay_peak_g.
_PEAK_BRACKET_TOL_G = 1e-5


def _saturated_at(p: HandlingParams, speed_kph: float, ay_g: float) -> bool:
    """True when the frozen per-point physics flags an axle saturated at ay_g."""
    probe = compute_handling_diagram(p=p, speed_kph=speed_kph, max_ay_g=ay_g, n_points=2)
    return probe["points"][-1].get("state") in _SATURATED_STATES


def _locate_peak_g(p: HandlingParams, speed_kph: float, lo_g: float, hi_g: float) -> float:
    """Smallest lateral acceleration (g) at which an axle saturates, between a sweep
    point that is not saturated (lo_g) and the next one that is (hi_g)."""
    while hi_g - lo_g > _PEAK_BRACKET_TOL_G:
        mid = 0.5 * (lo_g + hi_g)
        if _saturated_at(p, speed_kph, mid):
            hi_g = mid
        else:
            lo_g = mid
    return hi_g


def compute_handling_diagram_bounded(
    p: HandlingParams,
    speed_kph: float = 100.0,
    max_ay_g: float = 1.30,
    n_points: int = 40,
) -> Dict[str, Any]:
    """Frozen handling diagram truncated at the first axle saturation."""
    diag = compute_handling_diagram(
        p=p, speed_kph=speed_kph, max_ay_g=max_ay_g, n_points=n_points
    )
    points = diag.get("points") or []
    first_sat = next(
        (
            i
            for i, pt in enumerate(points)
            if pt.get("state") in _SATURATED_STATES
        ),
        None,
    )
    if first_sat is not None and first_sat < len(points) - 1:
        diag["points"] = points[: first_sat + 1]
        diag["ay_peak_g"] = round(float(diag["points"][-1]["ay_g"]), 3)
    if first_sat is not None and first_sat > 0:
        lo_g = float(points[first_sat - 1]["ay_g"])
        hi_g = float(points[first_sat]["ay_g"])
        diag["ay_peak_g"] = round(_locate_peak_g(p, speed_kph, lo_g, hi_g), 3)
    return diag
