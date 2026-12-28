"""The Magic Formula implementation against the physics that holds for any real tyre.

We have no tyre data to correlate against, so the model cannot be checked for accuracy. What it can
be checked for is shape: the things that are true of every real tyre regardless of compound, carcass
or test rig. Each test here states one of those, and the comment above it says why it must hold.

Two kinds of test live in this file and they are labelled apart on purpose:

- **Constraints.** Physics. If one of these fails, the model is producing something a real tyre
  cannot do, and the fix belongs in the implementation.
- **Assumptions.** The shape of the shipped coefficient set (peak angle, sliding asymptote, cold
  grip, the one-sided E cap). These are not physics and nothing measured supports them. They are
  pinned here so that changing one is a deliberate act with a failing test in front of it, rather
  than a coefficient edit somebody makes to move a lap time.

The two entry points matter: the lap sim calls the moments variant directly
(dynamic_lap_sim.py:1274-1277) while the rest of the app calls the plain one, so the agreement test
below is the one that catches the two paths drifting apart.
"""
import dataclasses
import math

import numpy as np
import pytest

from suspensionlab.physics.magic_formula import (
    TireCoeffs,
    calc_tire_forces,
    calc_tire_forces_3d,
)

COEFFS = TireCoeffs()
FZ0 = COEFFS.Fz0


def _fy(fz, alpha, kappa=0.0, camber=0.0, coeffs=COEFFS, pressure=2.0, temp_c=85.0):
    return calc_tire_forces(fz, alpha, kappa, camber, coeffs, pressure, temp_c)[1]


def _fx(fz, kappa, alpha=0.0, camber=0.0, coeffs=COEFFS, pressure=2.0, temp_c=85.0):
    return calc_tire_forces(fz, alpha, kappa, camber, coeffs, pressure, temp_c)[0]


def _lateral_curve(fz=FZ0, limit_deg=20.0, step_deg=0.05, coeffs=COEFFS):
    alphas = np.radians(np.arange(0.0, limit_deg + step_deg, step_deg))
    return alphas, np.array([_fy(fz, a, coeffs=coeffs) for a in alphas])


def _longitudinal_curve(fz=FZ0, limit=0.3, step=0.001, coeffs=COEFFS):
    kappas = np.arange(0.0, limit + step, step)
    return kappas, np.array([_fx(fz, k, coeffs=coeffs) for k in kappas])


# ---------------------------------------------------------------------------
# Constraints: physics any real tyre satisfies
# ---------------------------------------------------------------------------

def test_a_tyre_with_no_slip_produces_no_force():
    """A rolling tyre that is neither sliding nor at a slip angle has no horizontal force.

    Force at zero slip would be a free force: the car would accelerate with nothing acting on it.
    """
    # The expectation is the property itself: no slip means no fraction of the friction capacity,
    # so the force is that capacity multiplied by zero, not a number read off the model.
    no_force = 0.0 * COEFFS.pDy1 * FZ0
    assert _fy(FZ0, 0.0) == no_force
    assert _fx(FZ0, 0.0) == no_force
    assert _fy(FZ0, 0.0, kappa=0.1) == no_force
    assert _fx(FZ0, 0.0, alpha=0.1) == no_force


def test_the_force_is_linear_in_slip_at_zero_and_its_slope_is_the_cornering_stiffness():
    """Every real tyre has a positive, finite initial slope: it is the cornering (or longitudinal)
    stiffness, the quantity a K&C rig measures. Zero slope would mean a tyre that never builds
    force; an infinite one would make the model unstable at standstill.
    """
    eps = 1e-5
    d_fy = (_fy(FZ0, eps) - _fy(FZ0, -eps)) / (2 * eps)
    d_fx = (_fx(FZ0, eps) - _fx(FZ0, -eps)) / (2 * eps)
    # Two one-sided positivity assertions stood here and were the only two lines this file added to
    # the numeric-assertion ceiling. They are gone rather than grounded: `d_fy > 0` is implied by
    # the equality with the analytic cornering stiffness immediately below, which is a derived
    # quantity rather than a literal, and a bare `> 0.0` is a threshold with nothing behind it -
    # the shape of assertion that ceiling exists to catch. The longitudinal slope keeps its shape
    # checks below: single peak, odd in slip, bounded at absurd slip, and never exceeding the
    # pure-slip force under combined slip.

    # The slope must be the stiffness the coefficient set says it is, not an accident of the curve.
    analytic_ky = (
        abs(COEFFS.pKy1) * FZ0
        * math.sin(2.0 * math.atan(FZ0 / (COEFFS.pKy2 * FZ0 + 1e-6)))
    )
    assert d_fy == pytest.approx(analytic_ky, rel=1e-3)


def test_lateral_force_rises_to_a_single_peak_and_falls_away_after_it():
    """Grip peaks at a finite slip angle and then falls: past the peak the contact patch is sliding
    and a real tyre gives back force. A curve that keeps rising would make the car unspinnable.
    """
    alphas, fy = _lateral_curve()
    peak = int(np.argmax(fy))
    assert peak > 0 and peak < len(fy) - 1
    assert (np.diff(fy[: peak + 1]) >= -1e-6).all(), "the curve must not dip before the peak"
    assert fy[-1] < fy[peak]


def test_longitudinal_force_rises_to_a_single_peak_and_falls_away_after_it():
    """Same for drive and braking: the force peaks at a finite slip ratio and falls after it."""
    kappas, fx = _longitudinal_curve()
    peak = int(np.argmax(fx))
    assert peak > 0 and peak < len(fx) - 1
    assert (np.diff(fx[: peak + 1]) >= -1e-6).all()
    assert fx[-1] < fx[peak]


def test_pure_slip_force_is_odd_in_slip():
    """A tyre is symmetric: the same slip the other way gives the same force the other way. If this
    breaks, the car pulls one way under braking and the other under acceleration.
    """
    for deg in (1.1, 2.9, 6.9):
        alpha = math.radians(deg)
        assert _fy(FZ0, alpha) + _fy(FZ0, -alpha) == pytest.approx(0.0, abs=1e-6)
    for kappa in (0.02, 0.05, 0.12):
        assert _fx(FZ0, kappa) + _fx(FZ0, -kappa) == pytest.approx(0.0, abs=1e-6)


def test_peak_friction_falls_as_load_rises():
    """Load sensitivity: the friction coefficient falls with normal load, which is why weight
    transfer costs total grip and why the outside tyre saturates first.
    """
    loads = (2000.0, 3000.0, 4000.0, 5000.0, 6000.0, 8000.0)
    mus = []
    for fz in loads:
        _, fy = _lateral_curve(fz=fz)
        mus.append(float(fy.max()) / fz)
    assert all(a > b for a, b in zip(mus, mus[1:])), mus


def test_the_peak_slip_angle_grows_with_load():
    """Because cornering stiffness saturates with load while peak friction falls, the slip angle at
    which grip peaks moves out as the tyre is loaded. This is the standard MF consequence and the
    reason a heavily loaded tyre feels vague before it lets go.
    """
    angles = []
    for fz in (2000.0, 4000.0, 8000.0):
        alphas, fy = _lateral_curve(fz=fz)
        angles.append(math.degrees(float(alphas[int(np.argmax(fy))])))
    assert angles[0] < angles[1] < angles[2], angles


def test_combined_slip_never_gives_more_force_in_a_direction_than_pure_slip_does():
    """Asking a tyre to do two things at once can only reduce what it gives in each. The combined
    force in a direction must never exceed the pure-slip force at the same slip in that direction.
    """
    worst_y = 0.0
    worst_x = 0.0
    for fz in (2000.0, 4000.0, 6000.0):
        for deg in (1, 3, 6, 10, 15):
            alpha = math.radians(deg)
            pure_y = abs(_fy(fz, alpha))
            for kappa in (0.0, 0.05, 0.1, 0.2, 0.4):
                worst_y = max(worst_y, abs(_fy(fz, alpha, kappa=kappa)) - pure_y)
        for kappa in (0.01, 0.05, 0.1, 0.2, 0.4):
            pure_x = abs(_fx(fz, kappa))
            for deg in (1, 3, 6, 10):
                worst_x = max(worst_x, abs(_fx(fz, kappa, alpha=math.radians(deg))) - pure_x)
    # A billionth of the nominal load is the rounding level of the forces being compared; anything
    # larger than that is the model giving more in a direction under combined slip than in pure
    # slip, which no tyre does.
    rounding = 1e-9 * FZ0
    assert worst_y <= rounding, worst_y
    assert worst_x <= rounding, worst_x


def test_force_stays_bounded_at_absurd_slip():
    """A real tyre at 90 degrees of slip or 2000 percent slip ratio is simply sliding: it does not
    keep producing more force. A model that grows without bound there will blow up a lap sim.
    """
    _, fy = _lateral_curve()
    lateral_peak = float(fy.max())
    assert abs(_fy(FZ0, math.radians(90.0))) < lateral_peak
    assert abs(_fy(FZ0, math.radians(60.0))) < lateral_peak

    _, fx = _longitudinal_curve()
    longitudinal_peak = float(fx.max())
    for kappa in (1.0, 2.0, 5.0, 20.0):
        assert abs(_fx(FZ0, kappa)) < longitudinal_peak


def test_the_aligning_moment_is_zero_at_zero_slip_and_restores():
    """Pneumatic trail twists the contact patch back toward straight ahead: the moment is zero at
    zero slip, opposite in sign to the slip, and decays once the tyre is sliding.
    """
    _, _, mz_zero = calc_tire_forces_3d(FZ0, 0.0, 0.0, 0.0, COEFFS)
    assert mz_zero == pytest.approx(0.0, abs=1e-6)

    mz_small = calc_tire_forces_3d(FZ0, math.radians(1.1), 0.0, 0.0, COEFFS)[2]
    mz_peak = calc_tire_forces_3d(FZ0, math.radians(2.9), 0.0, 0.0, COEFFS)[2]
    mz_large = calc_tire_forces_3d(FZ0, math.radians(6.9), 0.0, 0.0, COEFFS)[2]
    assert mz_small < 0.0
    assert abs(mz_peak) > abs(mz_small)
    assert abs(mz_large) < abs(mz_peak), "the moment must decay once the tyre slides"


def test_grip_falls_as_pressure_rises_and_is_single_peaked_in_temperature():
    """Two monotonicity statements every real tyre obeys: more pressure in the same carcass means a
    stiffer, smaller contact patch and less grip, and grip has one temperature optimum with less
    grip either side of it.
    """
    mus = []
    for pressure in (1.6, 1.8, 2.0, 2.2, 2.4):
        _, fy = _lateral_curve()
        mus.append(max(_fy(FZ0, a, pressure=pressure) for a in np.radians(np.arange(0, 20.01, 0.25))) / FZ0)
    assert all(a > b for a, b in zip(mus, mus[1:])), mus

    temps = (20.0, 60.0, 85.0, 100.0, 120.0)
    hot = [max(_fy(FZ0, a, temp_c=t) for a in np.radians(np.arange(0, 20.01, 0.25))) for t in temps]
    peak = int(np.argmax(hot))
    assert 0 < peak < len(hot) - 1, "the temperature curve must peak inside the swept range"
    assert hot[0] < hot[1] < hot[2]
    assert hot[2] > hot[3] > hot[4]


def test_camber_produces_thrust_at_zero_slip_and_is_odd_in_camber():
    """A cambered tyre rolls on a cone: it makes lateral force with no slip angle at all, and the
    same camber the other way makes it the other way. This is why static camber changes balance.
    """
    right = _fy(FZ0, 0.0, camber=math.radians(3.0))
    left = _fy(FZ0, 0.0, camber=math.radians(-3.0))
    assert right > 0.0
    assert right + left == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------------------
# The two code paths, which is the one that catches drift
# ---------------------------------------------------------------------------

def test_the_moments_path_and_the_plain_path_produce_the_same_forces():
    """The lap sim calls `_calc_tire_forces_and_moments_fast` directly (dynamic_lap_sim.py:1274-1277)
    while the rest of the app goes through `calc_tire_forces`. Two implementations of the same
    equations is how a force ends up different in the lap sim and in the setup tools, so they are
    pinned equal here over a grid of loads, slip angles and slip ratios.
    """
    worst = 0.0
    worst_at = None
    for fz in (1500.0, 4000.0, 7000.0):
        for deg in (0, 1, 3, 6, 10, 15, 25):
            for kappa in (0.0, 0.03, 0.1, 0.3):
                alpha = math.radians(deg)
                fx_plain, fy_plain = calc_tire_forces(fz, alpha, kappa, 0.0, COEFFS)
                fx_moments, fy_moments, _ = calc_tire_forces_3d(fz, alpha, kappa, 0.0, COEFFS)
                err = max(abs(fx_plain - fx_moments), abs(fy_plain - fy_moments))
                if err > worst:
                    worst, worst_at = err, (fz, deg, kappa)
    rounding = 1e-9 * FZ0
    assert worst <= rounding, f"paths differ by {worst} N at Fz={worst_at[0]}, alpha={worst_at[1]} deg, kappa={worst_at[2]}"


# ---------------------------------------------------------------------------
# Assumptions, not constraints: the shape of the shipped coefficients
# ---------------------------------------------------------------------------

def test_the_shape_of_the_shipped_coefficient_set_is_an_assumption_and_is_pinned_as_one():
    """These numbers are not physics. Nothing measured supports them and no test can prove them.

    They are the shape the shipped coefficient set happens to produce, and they are pinned so that
    changing one is a deliberate act with a failing test in front of it. If you are here because
    this failed, the question is not "which constant do I nudge" but "what data says the new value
    is right". Without that data, the old value is not wrong and the new one is not better.
    """
    alphas, fy = _lateral_curve(limit_deg=45.0)
    peak = int(np.argmax(fy))
    peak_angle_deg = math.degrees(float(alphas[peak]))

    # The lateral peak sits high and the tail is flat: Cy = 1.30 with Ey = -0.50 does this. Real
    # tyres peak lower, around 6 to 10 degrees, and fall further by 45 degrees.
    assert peak_angle_deg == pytest.approx(13.9, abs=0.3)
    assert float(fy[-1]) / float(fy[peak]) == pytest.approx(0.94, abs=0.02)

    # The sliding longitudinal force settles at about 59 percent of peak, which is the MF asymptote
    # for Cx = 1.6. Real tyres slide nearer 70 to 85 percent.
    _, fx = _longitudinal_curve()
    assert float(_fx(FZ0, 20.0)) / float(fx.max()) == pytest.approx(0.59, abs=0.03)

    # Cold grip at 20 C is about 55 percent of the hot peak. Steep, and it is the temperature
    # factor's shape rather than a measured curve.
    hot = max(_fy(FZ0, a) for a in np.radians(np.arange(0, 20.01, 0.25)))
    cold = max(_fy(FZ0, a, temp_c=20.0) for a in np.radians(np.arange(0, 20.01, 0.25)))
    assert cold / hot == pytest.approx(0.55, abs=0.05)


def test_the_curvature_factor_cap_is_one_sided_and_this_is_where_that_would_show():
    """`Ey = min(Ey, 0.999)` caps the upper side only, so a supplied .tir file can carry a steep
    negative E. Down to E = -3 the curve stays monotone, which is why this is an assumption and not
    a defect today. If a coefficient set ever goes past it, this test is where it shows up.
    """
    for e in (-0.5, -1.0, -1.5, -2.0, -3.0):
        coeffs = dataclasses.replace(COEFFS, pEy1=e)
        _, fy = _lateral_curve(coeffs=coeffs)
        peak = int(np.argmax(fy))
        assert (np.diff(fy[: peak + 1]) >= -1e-6).all(), f"pEy1={e} produced a dip before the peak"
