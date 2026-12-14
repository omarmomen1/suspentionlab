"""Aligning and overturning moments from contact-patch mechanics, not from a fitted curve.

What this models, and from what
-------------------------------
A loaded tyre stands on a patch of a length set by how far the carcass deflects into
the ground. Inside that patch the tread is carried sideways by the slip, the shear
stress grows linearly from the leading edge, and it is capped where it would exceed
the local friction available. Two moments follow from that distribution and nothing
else is needed:

* the aligning moment ``Mz`` is the moment of the shear distribution about the patch
  centre, and the pneumatic trail ``t`` is that moment divided by the lateral force;
* the overturning moment ``Mx`` is the lateral force acting at the contact point
  below the wheel centre, plus the offset of the contact patch caused by inclination.

No coefficient here is chosen to make a measured curve line up. Every input is either
a dimensional property of the tyre (unloaded radius, vertical stiffness, section
height) or a quantity the force model already computes for itself (cornering
stiffness, friction coefficient, lateral force). The bristle stiffness is not a free
parameter: it is solved so that this patch's small-slip cornering stiffness equals the
cornering stiffness the force model already reports, which is what makes the trail a
consequence of the patch rather than a curve through the data.

Conventions, and where they are pinned
--------------------------------------
Pinned from the TYDEX Format Reference Manual, Release 1.3 (KIT, 1997), section 2.6
"Axis Systems", which defines three right-handed systems, each with the forces and
moments "acting from tyre to rim":

* H system: origin at the wheel centre, ``ZH`` perpendicular to the track surface and
  pointing up, ``XH`` in the wheel's central plane parallel to the ground.
* W system: same orientation as H, origin at the wheel intersection point, i.e. the
  contact point, one loaded radius below the wheel centre. H and W therefore differ by
  a pure translation, so ``Mz`` is identical in the two and ``Mx`` differs by exactly
  the loaded radius times the lateral force. That identity is the check used on the
  measured H/W twins.
* Signs: with ``ZH`` up and the axes right-handed, a positive lateral force applied at
  the contact point produces a positive moment about ``XH`` (the force acts below the
  centre), and the aligning moment is the one that opposes the slip, so
  ``Mz = -t * Fy`` with ``t > 0``.

Assumptions, stated rather than hidden
--------------------------------------
* The vertical pressure distribution along the patch is parabolic. It affects only
  where sliding begins, not the zero-slip trail, which is ``L/6`` for any symmetric
  distribution.
* The patch is the chord of the deflected carcass: ``L = 2 * sqrt(2 R d - d^2)`` with
  ``d = Fz / k_z``.
* The contact patch's lateral offset under inclination is the section height times
  ``sin(gamma)``. This is a geometric model of a torus-like carcass and it is known to
  be too crude for a real belt: the validation records how far off it is.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple

#: How many points the shear distribution is sampled on. The integrals are smooth
#: except at the sliding boundary, so the error at 801 points is far below the
#: resolution of any measurement this is compared against.
_PATCH_SAMPLES = 801


class TireMomentError(ValueError):
    """A moment was asked for from inputs that cannot produce one."""


@dataclass(frozen=True)
class ContactPatch:
    """The patch a loaded tyre stands on, from geometry alone."""

    length_m: float
    vertical_deflection_m: float
    loaded_radius_m: float
    unloaded_radius_m: float
    vertical_stiffness_n_per_m: float

    @property
    def half_length_m(self) -> float:
        return 0.5 * self.length_m


def contact_patch(
    fz: float,
    *,
    unloaded_radius_m: float,
    vertical_stiffness_n_per_m: float,
) -> ContactPatch:
    """The chord of the carcass that touches the ground at vertical load ``fz``.

    ``d = Fz / k_z`` is the vertical deflection, and the chord of a circle of radius
    ``R`` cut by a plane ``d`` below its lowest point is ``2 * sqrt(2 R d - d^2)``.
    A deflection larger than the radius is not a tyre, so it is refused rather than
    clipped.
    """
    for name, value in (
        ("vertical load", fz),
        ("unloaded radius", unloaded_radius_m),
        ("vertical stiffness", vertical_stiffness_n_per_m),
    ):
        if not math.isfinite(value) or value <= 0.0:
            raise TireMomentError(f"{name} must be positive and finite, got {value!r}")
    deflection = fz / vertical_stiffness_n_per_m
    if deflection >= unloaded_radius_m:
        raise TireMomentError(
            f"a vertical deflection of {deflection:.4f} m is not a tyre of radius "
            f"{unloaded_radius_m:.4f} m; the vertical stiffness or the load is wrong"
        )
    length = 2.0 * math.sqrt(2.0 * unloaded_radius_m * deflection - deflection * deflection)
    return ContactPatch(
        length_m=length,
        vertical_deflection_m=deflection,
        loaded_radius_m=unloaded_radius_m - deflection,
        unloaded_radius_m=unloaded_radius_m,
        vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
    )


def _integral(y, x):
    """Trapezoid rule without depending on a numpy version's spelling of it."""
    import numpy as np

    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    return float(np.sum(0.5 * (y[1:] + y[:-1]) * np.diff(x)))


def _pressure_per_length(x, half_length: float, fz: float):
    """Parabolic pressure along the patch, in N per metre, integrating to ``fz``."""
    import numpy as np

    xi = x / half_length
    # p(x) = p0 (1 - xi^2) over |x| <= a, with the integral equal to Fz.
    return (3.0 * fz / (4.0 * half_length)) * np.clip(1.0 - xi * xi, 0.0, None)


def _shear_distribution(
    alpha_rad: float,
    fz: float,
    patch: ContactPatch,
    *,
    cornering_stiffness_n_per_rad: float,
    friction_coefficient: float,
) -> Tuple[object, object, object]:
    """The lateral shear stress along the patch, with the friction cap applied.

    Returns ``(x, q, p)``: sample positions, shear per unit length (N/m) and the
    available friction per unit length (N/m).
    """
    import numpy as np

    if cornering_stiffness_n_per_rad <= 0.0:
        raise TireMomentError(
            f"cornering stiffness must be positive, got {cornering_stiffness_n_per_rad}"
        )
    if friction_coefficient <= 0.0:
        raise TireMomentError(f"friction coefficient must be positive, got {friction_coefficient}")

    a = patch.half_length_m
    x = np.linspace(-a, a, _PATCH_SAMPLES)
    # Distance travelled through the patch from the leading edge: the tread element
    # enters at x = -a and leaves at x = +a, so its lateral deflection is
    # (x + a) * tan(alpha).
    travel = x + a
    tan_alpha = math.tan(alpha_rad)

    # Bristle stiffness per unit length, solved so that the uncapped small-slip
    # cornering stiffness equals the one the force model reports:
    #   Fy = k_b * tan(alpha) * integral(x + a) = k_b * tan(alpha) * L^2 / 2.
    k_bristle = 2.0 * cornering_stiffness_n_per_rad / (patch.length_m**2)

    p = _pressure_per_length(x, a, fz)
    available = friction_coefficient * p
    q = k_bristle * travel * tan_alpha
    q = np.clip(q, -available, available)
    return x, q, p


def pneumatic_trail(
    alpha_rad: float,
    fz: float,
    *,
    cornering_stiffness_n_per_rad: float,
    friction_coefficient: float,
    unloaded_radius_m: float,
    vertical_stiffness_n_per_m: float,
) -> float:
    """Pneumatic trail in metres: ``-Mz / Fy`` of the patch distribution.

    Positive means the resultant of the shear acts behind the patch centre, so the
    moment it produces opposes the slip. The zero-slip value is ``L/6`` whatever the
    pressure shape; sliding moves the resultant forward and the trail falls.
    """
    import numpy as np

    patch = contact_patch(
        fz,
        unloaded_radius_m=unloaded_radius_m,
        vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
    )
    if abs(math.tan(alpha_rad)) < 1e-12:
        return patch.length_m / 6.0
    x, q, _ = _shear_distribution(
        alpha_rad,
        fz,
        patch,
        cornering_stiffness_n_per_rad=cornering_stiffness_n_per_rad,
        friction_coefficient=friction_coefficient,
    )
    fy = _integral(q, x)
    # The resultant of the shear sits at x_c = integral(x q) / integral(q), measured
    # from the patch centre towards the trailing edge. The trail is that offset, so it
    # is positive when the resultant is behind the centre: at zero slip it is L/6 for
    # any symmetric pressure distribution, which is the classic result and is asserted
    # in the tests rather than assumed here.
    mz_distribution = _integral(x * q, x)
    if abs(fy) < 1e-9:
        return patch.length_m / 6.0
    return mz_distribution / fy


def aligning_moment(
    alpha_rad: float,
    fz: float,
    *,
    lateral_force_n: float,
    cornering_stiffness_n_per_rad: float,
    friction_coefficient: float,
    unloaded_radius_m: float,
    vertical_stiffness_n_per_m: float,
) -> float:
    """Aligning moment in N m about the vertical axis through the contact point.

    The moment is the trail times the lateral force the force model itself returns,
    with the sign that opposes the slip. Passing the force in rather than recomputing
    it is deliberate: the moment can never move a force.
    """
    trail = pneumatic_trail(
        alpha_rad,
        fz,
        cornering_stiffness_n_per_rad=cornering_stiffness_n_per_rad,
        friction_coefficient=friction_coefficient,
        unloaded_radius_m=unloaded_radius_m,
        vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
    )
    return -trail * float(lateral_force_n)


def overturning_moment(
    alpha_rad: float,
    camber_rad: float,
    fz: float,
    *,
    lateral_force_n: float,
    section_height_m: float,
    unloaded_radius_m: float,
    vertical_stiffness_n_per_m: float,
    include_inclination_offset: bool = False,
) -> float:
    """Overturning moment in N m about the longitudinal axis through the wheel centre.

    Two contributions are available:

    * the lateral force acts one loaded radius below the wheel centre, giving
      ``+ r_l * Fy``. This is geometry, and it is what the measured curves show;
    * inclination would move the contact patch sideways by ``h * sin(gamma)`` for a
      carcass that stays a rigid torus, giving ``- Fz * h * sin(gamma)``.

    The second term is **off by default** because the measured curves refute it: on the
    KIT inner-drum set the mean overturning moment moves by only a few Nm between zero
    camber and +/-10 deg, about one fifteenth of what the geometric offset would give.
    A real belt absorbs that offset laterally. The term is kept, and kept switchable,
    so the discrepancy is visible in code rather than quietly dropped; the validation
    script reports both.
    """
    if not math.isfinite(camber_rad):
        raise TireMomentError(f"camber must be finite, got {camber_rad!r}")
    patch = contact_patch(
        fz,
        unloaded_radius_m=unloaded_radius_m,
        vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
    )
    if section_height_m <= 0.0:
        raise TireMomentError(f"section height must be positive, got {section_height_m}")
    moment = patch.loaded_radius_m * float(lateral_force_n)
    if include_inclination_offset:
        moment -= fz * section_height_m * math.sin(camber_rad)
    return moment


def moments(
    alpha_rad: float,
    fz: float,
    camber_rad: float = 0.0,
    *,
    lateral_force_n: float,
    cornering_stiffness_n_per_rad: float,
    friction_coefficient: float,
    unloaded_radius_m: float,
    vertical_stiffness_n_per_m: float,
    section_height_m: float,
    include_inclination_offset: bool = False,
) -> dict:
    """Both moments, the trail they imply, and the patch they came from."""
    patch = contact_patch(
        fz,
        unloaded_radius_m=unloaded_radius_m,
        vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
    )
    trail = pneumatic_trail(
        alpha_rad,
        fz,
        cornering_stiffness_n_per_rad=cornering_stiffness_n_per_rad,
        friction_coefficient=friction_coefficient,
        unloaded_radius_m=unloaded_radius_m,
        vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
    )
    return {
        "mz_n_m": -trail * float(lateral_force_n),
        "mx_n_m": overturning_moment(
            alpha_rad,
            camber_rad,
            fz,
            lateral_force_n=lateral_force_n,
            section_height_m=section_height_m,
            unloaded_radius_m=unloaded_radius_m,
            vertical_stiffness_n_per_m=vertical_stiffness_n_per_m,
            include_inclination_offset=include_inclination_offset,
        ),
        "pneumatic_trail_m": trail,
        "contact_patch_length_m": patch.length_m,
        "vertical_deflection_m": patch.vertical_deflection_m,
        "loaded_radius_m": patch.loaded_radius_m,
    }
