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

# The heights the frozen sweep falls back to when the car carries no K&C table. They are the
# static values of the model's own canonical kinematics table (handling_model.HandlingParams
# builds it at rc_z = 0.05 front / 0.06 rear), because that table is what the sweep actually
# evaluates when a car carries no K&C study. Keeping a different pair here made the one panel
# that discloses the assumption print heights nobody used.
_FALLBACK_ROLL_CENTER_M = {"front": 0.05, "rear": 0.06}


def resolve_roll_center_heights(p: HandlingParams) -> Dict[str, float]:
    """The static roll centre heights the frozen sweep will use for this car.

    The frozen module prefers the car's own kinematics table over its 0.10/0.12
    fallback, and its default table sits at 0.05 m front / 0.06 m rear. Reading the
    table here, the same way, is what keeps the printed assumption equal to the
    height the numbers were computed with.
    """
    heights = dict(_FALLBACK_ROLL_CENTER_M)
    for side, lut in (("front", p.kinematics_lut_f), ("rear", p.kinematics_lut_r)):
        if lut is None:
            continue
        try:
            heights[side] = float(lut.evaluate(0.0).get("h_rc", heights[side]))
        except Exception:
            continue
    return {"front": round(float(heights["front"]), 6), "rear": round(float(heights["rear"]), 6)}


def roll_center_notice(diagram: Dict[str, Any]) -> str:
    """The assumption notice, built from the heights the solve used."""
    heights = diagram.get("roll_center_heights_m") or _FALLBACK_ROLL_CENTER_M
    front = float(heights.get("front", _FALLBACK_ROLL_CENTER_M["front"]))
    rear = float(heights.get("rear", _FALLBACK_ROLL_CENTER_M["rear"]))
    return (
        f"Roll center heights defaulted ({front:.2f} m front / {rear:.2f} m rear) "
        "without a K&C LUT."
    )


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
    diag["roll_center_heights_m"] = resolve_roll_center_heights(p)
    return diag
