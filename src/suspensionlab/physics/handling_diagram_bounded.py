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
"""

from typing import Any, Dict

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams

_SATURATED_STATES = ("FRONT_SATURATED", "REAR_SATURATED")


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
    return diag
