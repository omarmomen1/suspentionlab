"""Constraints that must hold for any real tyre, checked on the v1 Magic Formula.

These are not correlations against measured data - none exists for this model. They are
the statements that are true of any pneumatic tyre, so a model that breaks them is wrong
whatever its coefficients:

* a combined-slip state can never produce more total force than the tyre's strongest pure
  state (the friction limit is a property of the contact, not of the direction);
* the force cannot fall off a cliff as load rises, and it must stay defined outside the
  declared envelope instead of silently going to zero;
* grip has to fall when the tyre overheats. That is the only reason a thermal term exists.

Run: pytest tests/test_tyre_physics_constraints.py
"""
import math

import numpy as np
import pytest

from suspensionlab.physics.magic_formula import TireCoeffs, calc_tire_forces

FZ_NOMINAL = 4000.0


def _peak_lateral(fz: float, coeffs: TireCoeffs, n: int = 2001) -> float:
    return max(
        abs(calc_tire_forces(fz, float(a), 0.0, 0.0, coeffs)[1])
        for a in np.linspace(0.0, math.pi / 2.0, n)
    )


def _peak_longitudinal(fz: float, coeffs: TireCoeffs, n: int = 2001) -> float:
    return max(
        abs(calc_tire_forces(fz, 0.0, float(k), 0.0, coeffs)[0])
        for k in np.linspace(0.0, 0.6, n)
    )


def test_combined_slip_cannot_beat_the_strongest_pure_state():
    """Total force in mixed slip must stay inside the larger of the two pure-slip peaks.

    Before: the guard scaled against a circle of radius max(mu_x, mu_y)*Fz = 4400 N while
    the pure lateral peak is 4200 N and the pure longitudinal peak 4306 N, so a mixed state
    reached 4400 N (alpha 7.8 deg, kappa -0.095) - more grip in a corner than the tyre has.
    """
    coeffs = TireCoeffs()
    peak_x = _peak_longitudinal(FZ_NOMINAL, coeffs)
    peak_y = _peak_lateral(FZ_NOMINAL, coeffs)
    limit = max(peak_x, peak_y)

    worst = (0.0, 0.0, 0.0)
    for alpha in np.linspace(-0.35, 0.35, 71):
        for kappa in np.linspace(-0.5, 0.5, 101):
            fx, fy = calc_tire_forces(FZ_NOMINAL, float(alpha), float(kappa), 0.0, coeffs)
            total = math.hypot(fx, fy)
            if total > worst[0]:
                worst = (total, float(alpha), float(kappa))

    assert worst[0] <= limit + 1e-6, (
        f"combined force {worst[0]:.1f} N at alpha={math.degrees(worst[1]):.1f} deg, "
        f"kappa={worst[2]:.3f} exceeds the strongest pure peak ({limit:.1f} N)"
    )


def test_lateral_force_does_not_fall_to_zero_at_high_load():
    """Grip must not disappear silently as load rises past the fitted envelope.

    Before: mu_y = pDy1 + pDy2*dfz reached zero at 46 kN, so the peak lateral force went
    6000 N at 40 kN, 2200 at 44 kN, 568 at 45.5 kN and exactly 0 from 46 kN upward.
    """
    coeffs = TireCoeffs()
    loads = [40000.0, 44000.0, 45500.0, 46000.0, 60000.0, 100000.0]
    peaks = [_peak_lateral(fz, coeffs) for fz in loads]

    assert all(p > 0.0 for p in peaks), f"lateral force vanished at high load: {list(zip(loads, peaks))}"
    # No cliff: the force just past the old collapse point still carries most of the force
    # just before it. The coefficients are only valid inside the envelope, so this is a
    # statement about a defined extrapolation, not a claim that the number is physical.
    at_46 = _peak_lateral(46000.0, coeffs)
    just_below = _peak_lateral(45900.0, coeffs)
    assert at_46 >= 0.9 * just_below, (
        f"force collapses from {just_below:.0f} N at 45.9 kN to {at_46:.0f} N at 46 kN"
    )
    assert peaks[-1] > 0.0 and at_46 >= 0.5 * peaks[0], (
        f"force at 46 kN ({at_46:.0f} N) is not a usable continuation of 40 kN ({peaks[0]:.0f} N)"
    )


def test_grip_falls_when_the_tyre_overheats():
    """An overheated tyre must make less force than a hot one, not the same as a cold one.

    Before: the thermal factor was max(0.55, 1 - 0.00015*dT^2), floored on both sides, so
    0 C and 300 C produced identical force (2239 N at 5 deg slip, 4 kN) and 140 C, 160 C
    and 200 C were all the same number.
    """
    coeffs = TireCoeffs()

    def fy(temperature_c: float) -> float:
        return calc_tire_forces(FZ_NOMINAL, math.radians(5.0), 0.0, 0.0, coeffs, 2.0, temperature_c)[1]

    optimal = fy(85.0)
    hot = fy(140.0)
    hotter = fy(160.0)
    overheated = fy(200.0)
    destroyed = fy(300.0)

    assert optimal > hot > hotter > overheated >= destroyed, (
        f"overheating does not keep costing grip: 85 C {optimal:.0f}, 140 C {hot:.0f}, "
        f"160 C {hotter:.0f}, 200 C {overheated:.0f}, 300 C {destroyed:.0f}"
    )
    assert overheated < fy(0.0), "an overheated tyre grips as well as a cold one"
    assert destroyed > 0.0, "the thermal guard must not take the tyre to zero force"


def test_the_cold_side_of_the_thermal_curve_is_unchanged():
    """The fix must not move any number below the point where the old curve went flat.

    The old floor bit at 139.8 C on the hot side and at 30.2 C on the cold side. The cold
    side keeps that floor, so every cold value is identical to before.
    """
    coeffs = TireCoeffs()

    def fy(temperature_c: float) -> float:
        return calc_tire_forces(FZ_NOMINAL, math.radians(5.0), 0.0, 0.0, coeffs, 2.0, temperature_c)[1]

    assert fy(0.0) == pytest.approx(fy(20.0), rel=1e-12)
    assert fy(20.0) == pytest.approx(fy(30.0), rel=1e-12)
    assert fy(60.0) > fy(30.0)
    assert fy(139.0) > fy(141.0), "the old floor is still flat just above 140 C"


def test_the_reference_point_is_the_force_the_defaults_make():
    """The reference point is corrected, not loosened: 4093.64 N at 5 degrees and 4 kN.

    This used to pin 3278.53 N, which was the force the old stiffness coefficients happened to
    make. They put the peak slip angle at 13.9 degrees at nominal load and 36.4 degrees at four
    times nominal; the corrected coefficients peak at 7.4 and 9.1 degrees and make 4093.64 N at
    5 degrees. The number moved because the tyre changed, and the tolerance is unchanged at
    1e-5, so this still pins an exact value rather than a range.
    """
    coeffs = TireCoeffs()
    fy = calc_tire_forces(FZ_NOMINAL, math.radians(5.0), 0.0, 0.0, coeffs, 2.0, 85.0)[1]
    fx = calc_tire_forces(FZ_NOMINAL, 0.0, 0.10, 0.0, coeffs, 2.0, 85.0)[0]
    peak = _peak_lateral(FZ_NOMINAL, coeffs)

    assert fy == pytest.approx(4093.64, rel=1e-5)
    assert fx == pytest.approx(4306.0, rel=1e-4)
    assert peak == pytest.approx(coeffs.pDy1 * FZ_NOMINAL, rel=1e-4)


def test_friction_still_falls_with_load_inside_the_envelope():
    """The load-sensitivity shape the model was built around must survive."""
    coeffs = TireCoeffs()
    mus = [_peak_lateral(fz, coeffs) / fz for fz in (500.0, 1000.0, 4000.0, 8000.0, 18000.0)]
    assert mus == sorted(mus, reverse=True), f"mu does not fall with load: {mus}"


def _peak_slip_angle_deg(coeffs, fz: float) -> float:
    import numpy as np

    from suspensionlab.physics.magic_formula import calc_tire_forces

    best = (0.0, 0.0)
    for a in np.linspace(0.0, 1.2, 2401):
        fy = abs(calc_tire_forces(fz, float(a), 0.0, 0.0, coeffs)[1])
        if fy > best[1]:
            best = (math.degrees(a), fy)
    return best[0]


def test_the_default_peak_slip_angle_is_a_race_tyre_number():
    """A tyre's peak sits at 6 to 10 degrees of slip, not at 14 and not at 36.

    The defaults put it at 12.4 degrees at a quarter of nominal load and 36.4 degrees at four
    times nominal, because Ky/Fz fell from 14.8 to 3.0. ApexSim's GT3 reference tyre peaks at
    6.1 to 9.7 degrees over the same range.
    """
    coeffs = TireCoeffs()
    for m in (0.25, 0.5, 1.0, 2.0):
        a = _peak_slip_angle_deg(coeffs, m * coeffs.Fz0)
        assert 6.0 <= a <= 10.0, f"peak slip angle is {a:.1f} degrees at {m}x nominal load"
    # and it must not drift far at four times nominal load either
    assert _peak_slip_angle_deg(coeffs, 4.0 * coeffs.Fz0) <= 12.0
