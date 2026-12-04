"""
Half-car bump stops and tyre liftoff: hand-derived references, per axle.

Same references as the quarter-car tests, with the two axles kept apart. The model has
a front and a rear stop and a front and a rear tyre clamp, each with its own constants,
so every check names its axle.

BUMP STOPS (energy). No dampers, no tyre damping, contact loss off, no longitudinal
acceleration, rear wheel delay off (speed 0). A road step of A on both axles puts
1/2 (k_tf + k_tr) A^2 into the two tyre springs, and that is the constant total energy:

    E = 1/2 m_s v_s^2 + 1/2 I_y w^2 + 1/2 m_uf v_uf^2 + 1/2 m_ur v_ur^2
        + 1/2 k_sf z_rel_f^2 + 1/2 k_sr z_rel_r^2
        + 1/2 k_tf (A - z_uf)^2 + 1/2 k_tr (A - z_ur)^2 + E_stop_f + E_stop_r
    E_stop(d) = (k/lam)(exp(lam d) - 1) - k d,   d = |z_rel| - gap

with z_rel_f = z_uf - (z_s - a theta) and z_rel_r = z_ur - (z_s + b theta). The ODE is
integrated here with tight tolerances through the model's own right-hand side, because
the public result does not expose wheel velocities.

TYRE LIFTOFF (onset and clamp only). With c_t = 0, a road step of -A puts k_t A on the
tyre at the first sample, before anything has moved. Per axle:

    W_f = (m_s b / L + m_uf) g       W_r = (m_s a / L + m_ur) g
    min Fz = W - k_t A  for A <= W / k_t;  0 (clamped) above that.

The two axles carry different loads and have different thresholds, so one drop can lift
the rear and not the front.

SCOPE. Onset and the clamp only. After liftoff the wheel has the spring preload and
its own weight and no ground, and the default stop rate is 0 with no separate droop
limit, so nothing arrests it. Liftoff duration and re-contact are not physical for a
default-parameter run. Modelling a droop limit is the owner's scope call.
"""

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from suspensionlab.physics import half_car as hc
from suspensionlab.physics.half_car import HalfCarParams, RoadProfile, run_half_car_analysis

G = 9.81
LAM = 40.0
RATE = 100000.0
GAP = 0.015
STEP = 0.06


def _stop_params(front_rate, rear_rate):
    return HalfCarParams(
        c_f=0.0, c_r=0.0, c_tf=0.0, c_tr=0.0, enable_contact_loss=False, a_x=0.0, speed_mps=0.0,
        bump_stop_comp_f=GAP, bump_stop_ext_f=-GAP, bump_stop_rate_f=front_rate, bump_stop_exp_f=LAM,
        bump_stop_comp_r=GAP, bump_stop_ext_r=-GAP, bump_stop_rate_r=rear_rate, bump_stop_exp_r=LAM,
    )


def _stop_energy(z_rel, rate):
    d = np.maximum(0.0, np.abs(z_rel) - GAP)
    return rate / LAM * (np.exp(LAM * d) - 1.0) - rate * d


def _integrate(p):
    zr = lambda t: np.full(np.shape(t), STEP)
    dzr = lambda t: np.zeros(np.shape(t))
    t = np.linspace(0.0, 1.0, 4001)
    s = solve_ivp(hc._half_car_ode, (0.0, 1.0), np.zeros(8), t_eval=t, args=(p, zr, dzr, 0.0),
                  method="DOP853", rtol=1e-10, atol=1e-12)
    assert s.success
    return s.y


def _energies(p, y, front_rate, rear_rate):
    z_s, dz_s, th, dth, zuf, duf, zur, dur = y
    z_rel_f = zuf - (z_s - p.a * th)
    z_rel_r = zur - (z_s + p.b * th)
    base = (
        0.5 * p.m_s * dz_s**2 + 0.5 * p.I_y * dth**2
        + 0.5 * p.m_uf * duf**2 + 0.5 * p.m_ur * dur**2
        + 0.5 * p.k_sf * z_rel_f**2 + 0.5 * p.k_sr * z_rel_r**2
        + 0.5 * p.k_tf * (STEP - zuf) ** 2 + 0.5 * p.k_tr * (STEP - zur) ** 2
    )
    stop_f = _stop_energy(z_rel_f, front_rate)
    stop_r = _stop_energy(z_rel_r, rear_rate)
    return base, stop_f, stop_r


@pytest.mark.parametrize("front_rate, rear_rate, axle", [(RATE, 0.0, "front"), (0.0, RATE, "rear"), (RATE, RATE, "both")])
def test_bump_stop_conserves_energy_per_axle(front_rate, rear_rate, axle):
    p = _stop_params(front_rate, rear_rate)
    base, stop_f, stop_r = _energies(p, _integrate(p), front_rate, rear_rate)
    expected = 0.5 * (p.k_tf + p.k_tr) * STEP**2
    # The stop on this axle stores a meaningful share, so the test cannot pass on a stop that never engages.
    if front_rate:
        assert stop_f.max() > 0.1 * expected
    if rear_rate:
        assert stop_r.max() > 0.1 * expected
    assert np.allclose(base + stop_f + stop_r, expected, rtol=1e-4)


def test_energy_check_discriminates_dropped_stop_terms_and_swapped_axles():
    p = _stop_params(RATE, 0.0)
    y = _integrate(p)
    base, stop_f, _ = _energies(p, y, RATE, 0.0)
    expected = 0.5 * (p.k_tf + p.k_tr) * STEP**2
    assert not np.allclose(base, expected, rtol=1e-4)  # stop term dropped
    _, _, wrong_rear = _energies(p, y, 0.0, RATE)  # same stop booked on the rear axle
    assert not np.allclose(base + wrong_rear, expected, rtol=1e-4)


@pytest.mark.parametrize("axle", ["front", "rear"])
def test_stop_force_is_zero_inside_gap_and_matches_closed_form_outside(axle):
    p = _stop_params(RATE, RATE)
    k = p.k_sf if axle == "front" else p.k_sr

    def force(delta):
        # z_s = theta = 0, so z_rel on this axle is the wheel offset. The other wheel stays at 0.
        z_uf, z_ur = (delta, 0.0) if axle == "front" else (0.0, delta)
        f_sf, f_sr, _, _ = hc._compute_forces(p, 0.0, 0.0, 0.0, 0.0, z_uf, 0.0, z_ur, 0.0)
        return float(f_sf if axle == "front" else f_sr)

    for delta in (-0.5 * GAP, 0.0, 0.5 * GAP, GAP):
        assert force(delta) == pytest.approx(k * delta, rel=1e-12, abs=1e-9)
    for d in (0.001, 0.01, 0.03, 0.05):
        # compression: spring k*z plus the stop
        assert force(GAP + d) == pytest.approx(k * (GAP + d) + RATE * (np.exp(LAM * d) - 1.0), rel=1e-9)
        # rebound: the stop pulls back, opposite sign
        assert force(-GAP - d) == pytest.approx(-k * (GAP + d) - RATE * (np.exp(LAM * d) - 1.0), rel=1e-9)


def test_current_behaviour_stop_force_stops_growing_beyond_50mm_of_stop_travel():
    """
    PINS TODAY'S BEHAVIOUR, DOES NOT BLESS IT.

    Past 50 mm beyond the gap the half-car stop force is held at its 50 mm value: the
    stop stops getting stiffer. The quarter-car continues linearly with the tangent
    stiffness there, so the two models disagree on what happens beyond 50 mm. Nothing
    documents which is intended. The owner needs to rule on it, and this is the test
    that changes when he does.
    """
    p = _stop_params(RATE, RATE)
    f50 = hc._compute_forces(p, 0.0, 0.0, 0.0, 0.0, GAP + 0.05, 0.0, 0.0, 0.0)[0]
    f80 = hc._compute_forces(p, 0.0, 0.0, 0.0, 0.0, GAP + 0.08, 0.0, 0.0, 0.0)[0]
    spring_extra = p.k_sf * 0.03
    assert float(f80 - f50) == pytest.approx(spring_extra, rel=1e-9)  # only the linear spring grew


# ---------------------------------------------------------------- liftoff

def _loads(p):
    L = p.a + p.b
    return (p.m_s * p.b / L + p.m_uf) * G, (p.m_s * p.a / L + p.m_ur) * G


def _drop(p, amplitude):
    r = run_half_car_analysis(p, RoadProfile(profile_type="step", amplitude=-amplitude, duration=2.0))
    return r


def _liftoff_params(**over):
    # speed so high the rear step lands one sample after the front step
    return HalfCarParams(c_tf=0.0, c_tr=0.0, speed_mps=1.0e6, **over)


def test_axle_thresholds_differ_because_the_axles_carry_different_loads():
    p = _liftoff_params()
    w_f, w_r = _loads(p)
    thr_f, thr_r = w_f / p.k_tf, w_r / p.k_tr
    assert thr_r < thr_f  # a=1.2 < b=1.4: the front axle carries more
    amplitude = 0.5 * (thr_f + thr_r)
    r = _drop(p, amplitude)
    assert r.liftoff_time_r is not None  # rear lifts
    assert r.liftoff_time_f is None  # front does not
    assert r.minimum_Fz_r == pytest.approx(0.0, abs=1e-6)
    # Front minimum is W_f - k_tf A, at the step sample.
    assert r.minimum_Fz_f == pytest.approx(w_f - p.k_tf * amplitude, rel=1e-3)


@pytest.mark.parametrize("fraction", [0.3, 0.5, 0.9])
def test_below_both_thresholds_min_load_is_w_minus_kt_a_per_axle(fraction):
    p = _liftoff_params()
    w_f, w_r = _loads(p)
    amplitude = fraction * min(w_f / p.k_tf, w_r / p.k_tr)
    r = _drop(p, amplitude)
    assert r.liftoff_time_f is None and r.liftoff_time_r is None
    assert r.minimum_Fz_f == pytest.approx(w_f - p.k_tf * amplitude, rel=1e-3)
    # The rear step lands one sample later, so the rear wheel has fallen a little: allow 0.5 percent of W_r.
    assert r.minimum_Fz_r == pytest.approx(w_r - p.k_tr * amplitude, abs=0.005 * w_r)


def test_above_both_thresholds_both_axles_clamp_to_zero():
    p = _liftoff_params()
    w_f, w_r = _loads(p)
    r = _drop(p, 1.2 * max(w_f / p.k_tf, w_r / p.k_tr))
    assert r.liftoff_time_f is not None and r.liftoff_time_r is not None
    assert r.minimum_Fz_f == pytest.approx(0.0, abs=1e-6)
    assert r.minimum_Fz_r == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("enable, multiple", [(True, None), (False, 3.0)])
def test_ode_clamp_sets_each_wheel_acceleration_at_the_step(enable, multiple):
    """
    The clamp in the equations of motion, not only in the reported load. At the step the
    spring and damper forces are zero, so each wheel feels only its tyre force. Clamped,
    that is -W_axle, so the wheel accelerates at -W_axle / m_u. Unclamped it is -k_t A.
    Evaluated directly at t = 0 with the state at rest, so no integration error.
    """
    p = HalfCarParams(c_tf=0.0, c_tr=0.0, enable_contact_loss=enable, speed_mps=0.0)
    w_f, w_r = _loads(p)
    amplitude = 3.0 * max(w_f / p.k_tf, w_r / p.k_tr)
    zr = lambda t: np.full(np.shape(t), -amplitude)
    dzr = lambda t: np.zeros(np.shape(t))
    d = hc._half_car_ode(0.0, np.zeros(8), p, zr, dzr, 0.0)
    ddz_uf, ddz_ur = d[5], d[7]
    if enable:
        assert ddz_uf == pytest.approx(-w_f / p.m_uf, rel=1e-12)
        assert ddz_ur == pytest.approx(-w_r / p.m_ur, rel=1e-12)
    else:
        assert ddz_uf == pytest.approx(-p.k_tf * amplitude / p.m_uf, rel=1e-12)
        assert ddz_ur == pytest.approx(-p.k_tr * amplitude / p.m_ur, rel=1e-12)
