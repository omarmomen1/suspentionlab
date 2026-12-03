"""Anti-roll bar rate conventions, and the one place that converts between them.

Two ARB conventions live in this codebase and both are internally correct:

* **Wheel rate (single-wheel)** - N/m, the rate felt at one wheel. This is what a
  setup sheet, the API schema and the UI quote: ``CanonicalVehicleSpec.k_arb_f``
  is documented "ARB stiffness at wheel [N/m]". Roll stiffness from a wheel rate
  carries half the track term, because a roll angle phi moves each wheel by
  ``track/2 * phi``:

      K_phi = 2 * k_wheel * (track / 2) ** 2 = 0.5 * k_wheel * track ** 2

* **Differential (wheel-to-wheel) rate** - N/m, the rate against the relative
  displacement across the axle. This is what ``FullCarParams.k_arb_f`` means, by
  its own ODE (``F_arb_fl = k_arb_f * (z_rel_w_fl - z_rel_w_fr)``) and its
  stiffness matrix (``K_susp = K_s + H.T @ K_arb @ H`` with ``H`` differencing
  the axle). Roll stiffness from a differential rate carries the full track term:

      K_phi = k_differential * track ** 2

The two rates describe the same bar and differ by a factor of two:

      k_differential = 0.5 * k_wheel

Every boundary that hands a wheel-rate input to ``FullCarParams`` must convert.
``full_car.arb_rate_to_roll_stiffness`` already documents both conventions; this
module owns the conversion itself so there is exactly one of it.
"""

from typing import Any, Mapping

__all__ = [
    "WHEEL_TO_DIFFERENTIAL",
    "differential_to_wheel_rate",
    "differential_rate_to_roll_stiffness",
    "full_car_arb_from_wheel_rates",
    "wheel_rate_to_differential",
    "wheel_rate_to_roll_stiffness",
]

#: A differential (wheel-to-wheel) rate is half the single-wheel rate of the same bar.
WHEEL_TO_DIFFERENTIAL = 0.5


def wheel_rate_to_differential(k_wheel_n_per_m: float) -> float:
    """Convert a single-wheel ARB rate [N/m] to the differential rate [N/m]."""
    return WHEEL_TO_DIFFERENTIAL * float(k_wheel_n_per_m)


def differential_to_wheel_rate(k_differential_n_per_m: float) -> float:
    """Convert a differential (wheel-to-wheel) ARB rate [N/m] to the single-wheel rate [N/m]."""
    return float(k_differential_n_per_m) / WHEEL_TO_DIFFERENTIAL


def wheel_rate_to_roll_stiffness(k_wheel_n_per_m: float, track_width_m: float) -> float:
    """Roll stiffness [N*m/rad] of a single-wheel ARB rate: 0.5 * k * track**2."""
    return WHEEL_TO_DIFFERENTIAL * float(k_wheel_n_per_m) * (float(track_width_m) ** 2)


def differential_rate_to_roll_stiffness(k_differential_n_per_m: float, track_width_m: float) -> float:
    """Roll stiffness [N*m/rad] of a differential ARB rate: k * track**2."""
    return float(k_differential_n_per_m) * (float(track_width_m) ** 2)


def full_car_arb_from_wheel_rates(params: Mapping[str, Any]) -> dict[str, Any]:
    """Copy a FullCarParams kwargs mapping, converting wheel-rate ARBs to differential.

    The API schema, the canonical presets and the UI all quote ARB rates at the
    wheel; ``FullCarParams`` consumes the differential rate. Call this once, where
    a request or a preset becomes ``FullCarParams``.
    """
    out = dict(params)
    for key in ("k_arb_f", "k_arb_r"):
        if key in out and out[key] is not None:
            out[key] = wheel_rate_to_differential(out[key])
    return out
