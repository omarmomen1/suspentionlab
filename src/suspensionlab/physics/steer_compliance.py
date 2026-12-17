"""
physics/steer_compliance.py
===========================
The steer-compliance term in the understeer gradient.

What the model computes without it is the tyre-plus-geometry part:

    K_us_tyre = m/L * (b/Cf - a/Cr)          [deg/g, with g folded in]

On a real car the front wheels also steer when the front axle pushes sideways:
bushes, the subframe, the rack mounts and the column all deflect. That steer is
proportional to the axle lateral force, so it is linear in lateral acceleration
and adds a constant to the understeer gradient:

    K_us_compliance = c_delta * W_f / 1000   [deg/g]

with c_delta in deg/kN and W_f the static front axle load in newtons. No tyre
model can supply c_delta: it is measurable only on a K&C rig.

Where the coefficient comes from. The published class-typical range for
suspension compliance deflection is 0.02 to 0.08 deg/kN (Reimpell & Stoll 2001,
The Automotive Chassis, Sec 3.4; Milliken & Milliken, RCVD, Ch. 17). The repo
already carries that range at physics/kinematics.py:1005-1009 and a tensor with
0.08 deg/kN at physics/kinematics.py:220. This module takes the top of the
published range, 0.08 deg/kN, which is the value the repo already uses, and
carries it as an assumption. It is not fitted to anything.

What is deliberately not included:

* Rear steer compliance. The same coefficient applies at the rear, and it is the
  same size, about 0.5 deg/g on a 1.5 t car. Its SIGN is a design choice of the
  rear suspension (a toe-in-under-load design adds understeer, a toe-out design
  removes it), so adding it with either sign would be inventing a design. It is
  omitted and named here, and the size of the omission is stated in the label.
* Camber compliance. The tensor carries 0.12 deg/kN of camber compliance, but at
  1 g on a 1.5 t car that is about 1 deg of extra camber, which through this
  repo's own tyre model (pVy3 0.08, pVy4 0.02) produces about 13 N of camber
  thrust per axle. Against an axle cornering stiffness near 100 kN/rad that is
  0.01 deg of equivalent slip. It is real and it is negligible, and the tyre
  model already carries whatever camber the caller supplies.
* Aligning-torque steer compliance. The tensor's c_delta_mz, 0.02 deg/(Nm), does
  not survive a check: an aligning torque of 50 to 150 Nm per axle at 1 g would
  give 1 to 3 deg of steer, which no car does, and the coefficient has no
  citation. The published 0.02 to 0.08 deg/kN is per kN of lateral FORCE, so the
  Mz coefficient looks like the bottom of that range transcribed into the wrong
  unit. It is not used. Whoever wires that tensor into a solver should fix it
  first.
"""
from __future__ import annotations

from dataclasses import dataclass

GRAVITY = 9.81

#: Top of the published class-typical range, and the value the repo already
#: carries in ElastokinematicBushingTensor. Not fitted.
DEFAULT_STEER_COMPLIANCE_DEG_PER_KN = 0.08

STEER_COMPLIANCE_SOURCE = "assumed_published_range"

STEER_COMPLIANCE_BASIS = (
    "Reimpell & Stoll (2001) The Automotive Chassis Sec 3.4; Milliken & Milliken "
    "RCVD Ch. 17: class-typical suspension compliance deflection 0.02 to 0.08 deg/kN. "
    "0.08 is the top of the range and the value physics/kinematics.py already carries."
)

#: Rear steer compliance is not modelled; this is the size of what is missing at
#: the same coefficient, so a reader can see the scale of the omission.
REAR_COMPLIANCE_NOT_MODELLED_NOTE = (
    "Rear steer compliance is not included: the same coefficient is worth about the "
    "same again, and whether it adds or removes understeer depends on the rear "
    "suspension's toe-under-load curve, which the model does not have."
)


@dataclass(frozen=True)
class ComplianceUndersteer:
    """The compliance part of the understeer gradient for one vehicle."""

    deg_per_g: float
    front_axle_load_n: float
    coefficient_deg_per_kn: float
    source: str = STEER_COMPLIANCE_SOURCE
    basis: str = STEER_COMPLIANCE_BASIS
    note: str = REAR_COMPLIANCE_NOT_MODELLED_NOTE


def compliance_understeer_deg_per_g(
    mass_kg: float,
    cog_dist_front_m: float,
    wheelbase_m: float,
    coefficient_deg_per_kn: float = DEFAULT_STEER_COMPLIANCE_DEG_PER_KN,
) -> ComplianceUndersteer:
    """Steer compliance's contribution to K_us [deg/g].

    Linear in the front axle lateral force, so at one g it is the coefficient
    times the static front axle load in kN. A coefficient of zero returns zero,
    which is how a caller that has K&C data says "I have measured this".
    """
    if wheelbase_m <= 0.0:
        raise ValueError("wheelbase must be positive")
    if not (0.0 < cog_dist_front_m < wheelbase_m):
        raise ValueError("CoG must sit between the axles")
    if coefficient_deg_per_kn < 0.0:
        raise ValueError("steer compliance cannot be negative")

    b = wheelbase_m - cog_dist_front_m
    front_axle_load = mass_kg * GRAVITY * (b / wheelbase_m)
    return ComplianceUndersteer(
        deg_per_g=float(coefficient_deg_per_kn) * front_axle_load / 1000.0,
        front_axle_load_n=front_axle_load,
        coefficient_deg_per_kn=float(coefficient_deg_per_kn),
    )
