"""Disclose where a 14-DOF lap ran outside the aerodynamic model's validated envelope.

`suspension_aero_coupling.MultidimensionalAeroMap` already knows how to say this: `evaluate_5d`
returns a `PhysicsValidityStatus` and a warning list, including
"Operating point (rh_f=... mm) outside validated envelope", and its `check_bounds` docstring
states the domain as front ride height >= 20 mm.

The 14-DOF lap never asked. `dynamic_lap_sim.py` calls the plain `evaluate()`, which returns
coefficients and nothing else, so a lap that spent most of its length below 20 mm came back with
`solver_warnings: []` and `validity_record.status: SIMULATION_ESTIMATE`.

This module runs that same diagnostic over the ride heights the lap already logged, and reports
what it finds. It writes warnings and a status; it does not compute, adjust or clamp a number.
The solver's own 5 mm floor is disclosed here too, because a chart that ends on a wall reads as
a measurement unless something says otherwise.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# The solver floors the front and rear ride height at this value before it evaluates aero
# (physics/dynamic_lap_sim.py, the `max(5.0, ...)` on both axes). It is physics and stays.
SOLVER_RIDE_HEIGHT_FLOOR_MM = 5.0

# A sample within this of the floor is treated as sitting on it. The solver writes the floor
# value exactly, so the tolerance only absorbs float formatting on the way through the payload.
FLOOR_TOLERANCE_MM = 1e-6


def _series(telemetry: Dict[str, Any], *names: str) -> Optional[List[float]]:
    for name in names:
        values = telemetry.get(name)
        if isinstance(values, list) and values:
            return [float(v) for v in values if isinstance(v, (int, float))]
    return None


def annotate_aero_envelope(
    payload: Dict[str, Any],
    aero_map: Any,
    lap_time_s: Optional[float] = None,
) -> Dict[str, Any]:
    """Add the aero envelope verdict and the ride-height floor note to a lap payload.

    Reads only the arrays the payload already carries, so every number in it is untouched.
    """
    telemetry = payload.get("telemetry")
    if not isinstance(telemetry, dict):
        return payload

    front = _series(telemetry, "ride_height_front_mm")
    rear = _series(telemetry, "ride_height_rear_mm")
    speeds = _series(telemetry, "speeds_ms")
    if speeds is None:
        speeds_kmh = _series(telemetry, "speeds_kmh")
        speeds = [v / 3.6 for v in speeds_kmh] if speeds_kmh else None
    if not front or not rear or not speeds:
        return payload
    pitch = _series(telemetry, "pitch_deg") or []
    roll = _series(telemetry, "roll_deg") or []

    count = min(len(front), len(rear), len(speeds))
    if count == 0:
        return payload

    outside = 0
    worst_front = front[0]
    first_outside: Optional[int] = None
    for i in range(count):
        rh_f, rh_r = front[i], rear[i]
        status = aero_map.evaluate_5d(
            speed_mps=speeds[i],
            front_rh_mm=rh_f,
            rear_rh_mm=rh_r,
            pitch_deg=pitch[i] if i < len(pitch) else 0.0,
            roll_deg=roll[i] if i < len(roll) else 0.0,
        )[4]
        if str(getattr(status, "value", status)) in ("EXTRAPOLATED", "UNSUPPORTED"):
            outside += 1
            if first_outside is None:
                first_outside = i
            worst_front = min(worst_front, rh_f)

    warnings: List[str] = payload.setdefault("solver_warnings", [])
    if outside:
        envelope_floor = float(getattr(aero_map, "rh_min_mm", 20.0))
        share = 100.0 * outside / count
        lap_clause = ""
        if lap_time_s:
            lap_clause = f", {lap_time_s * outside / count:.2f} s of a {lap_time_s:.2f} s lap"
        warnings.append(
            f"Aerodynamic model extrapolated: {outside} of {count} samples ({share:.1f}%{lap_clause}) "
            f"ran outside the validated envelope, which starts at {envelope_floor:.1f} mm front ride "
            f"height. The front reached {worst_front:.2f} mm. The lap and its figures are reported as "
            "an extrapolation of the aero map, not as a supported operating point."
        )

    floored_front = sum(1 for v in front[:count] if v <= SOLVER_RIDE_HEIGHT_FLOOR_MM + FLOOR_TOLERANCE_MM)
    floored_rear = sum(1 for v in rear[:count] if v <= SOLVER_RIDE_HEIGHT_FLOOR_MM + FLOOR_TOLERANCE_MM)
    if floored_front or floored_rear:
        detail = []
        if floored_front:
            detail.append(f"front {floored_front} of {count}")
        if floored_rear:
            detail.append(f"rear {floored_rear} of {count}")
        warnings.append(
            f"Ride height is floored at {SOLVER_RIDE_HEIGHT_FLOOR_MM:.1f} mm in the solver, and the "
            f"channel on this page shows the floored value: {', '.join(detail)} samples sit on the "
            "floor. The unbounded minimum is lower than the chart can show."
        )

    if outside:
        record = payload.get("validity_record")
        if isinstance(record, dict):
            record["status"] = "EXTRAPOLATED"
            record["extrapolation_status"] = True
            record.setdefault("warnings", []).append(
                f"{outside} of {count} samples outside the aero model's validated envelope "
                f"(front ride height below {float(getattr(aero_map, 'rh_min_mm', 20.0)):.1f} mm)."
            )

    return payload
