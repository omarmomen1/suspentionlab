"""SL-10: validated-domain check for the quarter-car ride model.

The linear quarter-car is only informative inside a bounded body-frequency /
damping-ratio window. The physics package is hash-frozen, so this check lives
here and is appended to the validity report by the route layer.
"""
from __future__ import annotations

import math
from typing import Any, Optional

# The body-frequency window in which the linear quarter-car says anything useful. This is
# not a ride-frequency target for any vehicle class: the class targets, with their published
# sources, live in suspensionlab.physics.ride_frequency_targets.CLASS_TARGETS.
FREQ_RANGE_HZ = (0.8, 2.0)
ZETA_RANGE = (0.15, 0.70)


def assess_ride_domain(params: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Return a ValidityCheck-shaped dict, or None when inputs are incomplete."""
    try:
        m_s = float(params.get("m_s"))
        k_s = float(params.get("k_s"))
        c = float(params.get("c"))
        mr = float(params.get("MR", 1.0))
    except (TypeError, ValueError):
        return {
            "label": "Validated ride domain",
            "status": "warn",
            "detail": "Ride frequency / damping ratio could not be computed from the supplied parameters.",
            "weight": 1.0,
        }

    if m_s <= 0 or k_s <= 0 or mr <= 0:
        return {
            "label": "Validated ride domain",
            "status": "fail",
            "detail": "Non-positive mass, spring rate or motion ratio.",
            "weight": 1.0,
        }

    wheel_rate = k_s * mr * mr
    f_n_hz = (wheel_rate / m_s) ** 0.5 / (2.0 * math.pi)
    zeta = c * mr * mr / (2.0 * (wheel_rate * m_s) ** 0.5)

    problems = []
    if not (FREQ_RANGE_HZ[0] <= f_n_hz <= FREQ_RANGE_HZ[1]):
        problems.append(
            f"ride frequency {f_n_hz:.2f} Hz outside {FREQ_RANGE_HZ[0]}-{FREQ_RANGE_HZ[1]} Hz"
        )
    if not (ZETA_RANGE[0] <= zeta <= ZETA_RANGE[1]):
        problems.append(f"damping ratio {zeta:.2f} outside {ZETA_RANGE[0]}-{ZETA_RANGE[1]}")

    if problems:
        return {
            "label": "Validated ride domain",
            "status": "fail",
            "detail": "; ".join(problems),
            "weight": 1.0,
        }

    return {
        "label": "Validated ride domain",
        "status": "pass",
        "detail": f"Inside the validated ride window ({f_n_hz:.2f} Hz, zeta {zeta:.2f}).",
        "weight": 1.0,
    }
