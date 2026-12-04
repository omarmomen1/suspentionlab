"""
Quarter-car tyre liftoff: onset and the clamp, hand-derived.

Reference. With c_t = 0 and a road step of -A, the tyre force at the first sample
after the step is k_t * A, because nothing has moved yet. The wheel then falls
toward the road, so tyre deflection and load only recover after that. The minimum
total load is therefore at the step:

    W = (m_s + m_u) g                 static tyre load
    min Fz = W - k_t * A              for A <= W / k_t
    min Fz = 0 (clamped)              for A  > W / k_t, liftoff starts at the step time

The threshold A* = W / k_t is computed from the parameters, not recorded.

SCOPE. This tests onset and the clamp only. It says nothing about what happens after
liftoff, and that part is not physical in this model. Once the clamp removes the
ground, the wheel feels the spring preload plus its own weight and nothing under
it. The default bump_stop_rate is 0 and there is no separate droop limit, so
nothing arrests the wheel and it accelerates away at roughly (m_s + m_u) g / m_u.
Liftoff duration, count and re-contact are therefore not credible for a run with
default parameters. Modelling a droop limit would be a scope change for the owner
and is not done here.
"""

import numpy as np
import pytest

from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

G = 9.81


def _run(fraction, **over):
    p = QuarterCarParams(c_t=0.0, enable_contact_loss=True, **over)
    w = (p.m_s + p.m_u) * G
    threshold = w / p.k_t
    prof = RoadProfile(profile_type="step", amplitude=-fraction * threshold, duration=2.0)
    r = run_quarter_car_analysis(p, prof)
    t_step = float(r.time[int(np.argmax(np.abs(r.z_r) > 0))])
    min_fz = w + float(np.min(-r.tire_load_var))
    return p, w, r, t_step, min_fz


@pytest.mark.parametrize("fraction", [0.3, 0.45, 0.9, 0.99])
def test_below_threshold_no_liftoff_and_min_load_is_w_minus_kt_a(fraction):
    p, w, r, _t, min_fz = _run(fraction)
    assert r.liftoff_time is None
    expected = w - p.k_t * (fraction * w / p.k_t)  # W (1 - fraction)
    assert min_fz == pytest.approx(expected, rel=1e-3)
    assert min_fz > 0.0


@pytest.mark.parametrize("fraction", [1.01, 1.1, 1.5, 3.0])
def test_above_threshold_load_clamps_to_zero_and_liftoff_starts_at_the_step(fraction):
    _p, _w, r, t_step, min_fz = _run(fraction)
    assert min_fz == pytest.approx(0.0, abs=1e-6)
    assert r.liftoff_time is not None
    assert r.liftoff_time == pytest.approx(t_step, abs=1.5e-3)


def test_threshold_scales_with_tyre_rate_and_mass():
    """A stiffer tyre lifts off at a smaller drop: A* = W / k_t, so doubling k_t halves A*."""
    # Same physical drop, tyre twice as stiff: 0.9 A* of the soft tyre is 1.8 A* of the stiff one.
    soft = QuarterCarParams(c_t=0.0)
    drop = 0.9 * (soft.m_s + soft.m_u) * G / soft.k_t
    for k_t, expect_liftoff in ((soft.k_t, False), (2.0 * soft.k_t, True)):
        p = QuarterCarParams(c_t=0.0, k_t=k_t)
        r = run_quarter_car_analysis(p, RoadProfile(profile_type="step", amplitude=-drop, duration=2.0))
        assert (r.liftoff_time is not None) is expect_liftoff


def test_contact_loss_disabled_lets_load_go_negative():
    """The clamp is what produces the zero. Without it the same drop gives W - k_t*A < 0."""
    p = QuarterCarParams(c_t=0.0, enable_contact_loss=False)
    w = (p.m_s + p.m_u) * G
    a = 1.5 * w / p.k_t
    r = run_quarter_car_analysis(p, RoadProfile(profile_type="step", amplitude=-a, duration=2.0))
    min_fz = w + float(np.min(-r.tire_load_var))
    assert min_fz == pytest.approx(w - p.k_t * a, rel=1e-3)
    assert min_fz < 0.0


@pytest.mark.parametrize("enable, load_multiple", [(True, 1.0), (False, 3.0)])
def test_ode_clamp_sets_wheel_acceleration_at_the_step(enable, load_multiple):
    """
    The clamp in the equations of motion, not just in the reported load.

    Take a drop of 3 W / k_t. At the step the spring and damper forces are still zero
    (nothing has moved), so the wheel feels only the tyre force. Clamped, that is
    -W, so the wheel accelerates at -W / m_u. Unclamped it is -k_t * A = -3 W, so
    -3 W / m_u. One sample (1 ms) later the wheel speed is that acceleration times dt,
    to within the spring force that has built up over the sample (about 2 percent).
    This is the first sample only. It does not validate what follows (see the scope
    note in the module docstring).
    """
    p = QuarterCarParams(c_t=0.0, enable_contact_loss=enable)
    w = (p.m_s + p.m_u) * G
    r = run_quarter_car_analysis(p, RoadProfile(profile_type="step", amplitude=-3.0 * w / p.k_t, duration=2.0))
    i = int(np.argmax(np.abs(r.z_r) > 0))
    dt = float(r.time[i + 1] - r.time[i])
    expected = -load_multiple * w / p.m_u * dt
    assert r.dz_u[i + 1] == pytest.approx(expected, rel=0.05)
