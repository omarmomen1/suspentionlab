"""
physics/assumed_tyre_stiffness.py
=================================
One assumed tyre set, evaluated in one place.

/handling derives axle cornering stiffness from a tyre coefficient set on every
run. /yaw-dynamics used two module constants that no tyre model produced, and
the page scaled them with mass while pinning the CoG at mid-wheelbase, so the
two cancelled: every vehicle answered 0.268 deg/g on /yaw-dynamics whatever its
mass, wheelbase or weight distribution, against a figure that moves with the
car on /handling.

This module is the single source of that assumption. It evaluates the same
default coefficients /handling uses at the static axle loads the vehicle
geometry implies, so both pages answer from one assumption, and the assumption
can be labelled as an assumption wherever it reaches a number.

It is not a calibration and it is not measured data. The default coefficient set
is class-typical. A caller holding measured coefficients passes them in.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .magic_formula import TireCoeffs, calc_tire_forces
from .yaw_dynamics import BicycleModelParams, c_alpha_provenance

GRAVITY = 9.81

#: Half-width of the slip-angle probe, degrees. Small enough to sit inside the
#: linear range of the Magic Formula, large enough to stay out of float noise.
SLOPE_PROBE_DEG = 0.05

ASSUMED_TYRE_SET_LABEL = (
    "default tyre coefficients, pKy1 15.0, pKy2 2.0, Fz0 4000 N, no measured data"
)


def axle_cornering_stiffness(
    axle_load_n: float,
    coeffs: Optional[TireCoeffs] = None,
    camber_deg: float = 0.0,
) -> float:
    """Linearised axle cornering stiffness [N/rad] at a static axle load.

    Central difference of the axle lateral force against slip angle at zero
    slip, both wheels of the axle, through the same tyre function /handling
    uses. A bicycle model wants one number per axle and this is that number:
    the slope of the axle curve where the axle actually sits.
    """
    if not (axle_load_n > 0.0):
        raise ValueError("axle load must be positive")
    if coeffs is None:
        coeffs = TireCoeffs()
    d = math.radians(SLOPE_PROBE_DEG)
    per_tyre_load = axle_load_n / 2.0
    camber_rad = math.radians(camber_deg)
    _, fy_plus = calc_tire_forces(per_tyre_load, d, 0.0, camber_rad, coeffs)
    _, fy_minus = calc_tire_forces(per_tyre_load, -d, 0.0, camber_rad, coeffs)
    return 2.0 * ((fy_plus - fy_minus) / (2.0 * d))


@dataclass(frozen=True)
class AssumedAxleStiffness:
    """The assumed tyre set's answer for one vehicle."""

    front_n_per_rad: float
    rear_n_per_rad: float
    front_axle_load_n: float
    rear_axle_load_n: float
    label: str = ASSUMED_TYRE_SET_LABEL
    source: str = "assumed_tire_set"


def assumed_axle_stiffness(
    mass_kg: float,
    cog_dist_front_m: float,
    wheelbase_m: float,
    coeffs: Optional[TireCoeffs] = None,
    camber_deg: float = 0.0,
) -> AssumedAxleStiffness:
    """Evaluate the assumed tyre set at this vehicle's static axle loads.

    The front axle carries b/L of the weight and the rear carries a/L, with a
    the CoG-to-front-axle distance. Weight distribution is therefore an input,
    not a constant: a 60/40 car and a 50/50 car get different stiffnesses and a
    different understeer gradient, which is the point.
    """
    if not (mass_kg > 0.0):
        raise ValueError("mass must be positive")
    if not (wheelbase_m > 0.0):
        raise ValueError("wheelbase must be positive")
    if not (0.0 < cog_dist_front_m < wheelbase_m):
        raise ValueError("CoG must sit between the axles")

    a = float(cog_dist_front_m)
    b = float(wheelbase_m) - a
    weight = mass_kg * GRAVITY
    front_load = weight * (b / wheelbase_m)
    rear_load = weight * (a / wheelbase_m)

    return AssumedAxleStiffness(
        front_n_per_rad=axle_cornering_stiffness(front_load, coeffs, camber_deg),
        rear_n_per_rad=axle_cornering_stiffness(rear_load, coeffs, camber_deg),
        front_axle_load_n=front_load,
        rear_axle_load_n=rear_load,
    )


def _supplied(raw: dict, *keys: str) -> bool:
    return any(k in raw for k in keys)


def _first_present(raw: dict, *keys: str) -> float:
    """The first of `keys` the caller actually sent, as a float."""
    for key in keys:
        if key in raw:
            return float(raw[key])
    raise KeyError(f"none of {keys} present in params")


def bicycle_params_from_request(raw: dict, *, estimated: bool = False):
    """Build the bicycle model from a request body, with one assumed tyre set.

    A caller that did not supply an axle stiffness, or that flagged what it sent
    as its own estimate, is answered from the assumed tyre set evaluated at this
    vehicle's static axle loads. That is the only assumption on the path, and it
    says so through the provenance channel, which keeps the generic warning.

    Before this, an estimated stiffness was scaled from the generic car by the
    page and a missing one fell back to 120,000 / 140,000 N/rad, so the page's
    understeer gradient was the same 0.268 deg/g for every vehicle.
    """
    a = float(raw.get("a", raw.get("cog_dist_front", 1.35)))
    b = float(raw.get("b", 1.35))
    wheelbase = float(raw.get("wheelbase", a + b))
    mass = float(raw.get("m", raw.get("mass", 800.0)))

    # A caller that says its numbers are estimates has not supplied data, whatever
    # it put on the wire.
    front_supplied = _supplied(raw, "C_f", "C_alpha_front") and not estimated
    rear_supplied = _supplied(raw, "C_r", "C_alpha_rear") and not estimated

    assumed = None
    if not (front_supplied and rear_supplied):
        assumed = assumed_axle_stiffness(mass, a, wheelbase)

    c_alpha_front = (
        _first_present(raw, "C_f", "C_alpha_front") if front_supplied else assumed.front_n_per_rad
    )
    c_alpha_rear = (
        _first_present(raw, "C_r", "C_alpha_rear") if rear_supplied else assumed.rear_n_per_rad
    )

    params = BicycleModelParams(
        mass=mass,
        Iz=float(raw.get("I_z", raw.get("Iz", 1200.0))),
        wheelbase=wheelbase,
        cog_dist_front=a,
        C_alpha_front=c_alpha_front,
        C_alpha_rear=c_alpha_rear,
    )
    provenance = c_alpha_provenance(
        params.C_alpha_front,
        params.C_alpha_rear,
        front_supplied=front_supplied,
        rear_supplied=rear_supplied,
        front_from_assumed_set=not front_supplied,
        rear_from_assumed_set=not rear_supplied,
        assumed_set_label=(assumed.label if assumed is not None else None),
        axle_load_front_n=(assumed.front_axle_load_n if assumed is not None else None),
        axle_load_rear_n=(assumed.rear_axle_load_n if assumed is not None else None),
    )
    return params, provenance
