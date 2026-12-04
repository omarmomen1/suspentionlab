"""
Quarter-car bump stop: hand-derived references.

The older tests in test_quarter_car_bump_stop.py are relational (the stop engages,
travel falls, accel rises). They pass for a stop of any stiffness or shape. These
check the force law and its energy.

Reference (MR = 1, no dampers, no tyre damping, contact loss off): the system is
conservative. A road step of A puts 1/2 k_t A^2 into the tyre spring, and that is
the constant total energy:

    E = 1/2 m_s v_s^2 + 1/2 m_u v_u^2 + 1/2 k_w z_rel^2 + 1/2 k_t (z_r - z_u)^2 + E_stop
    E_stop(d) = (k/lam)(exp(lam d) - 1) - k d        (integral of k(exp(lam d) - 1))

with d = |travel| - gap. Nothing here is a recorded solver output. The 250 J below is
1/2 * 200000 * 0.05^2, computed in the test from the parameters.
"""

import numpy as np

from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

GAP = 0.020
RATE = 100000.0
LAM = 40.0
STEP = 0.05


def _run(rate=RATE, MR=1.0, amplitude=STEP):
    p = QuarterCarParams(
        c=0.0, c_t=0.0, MR=MR, enable_contact_loss=False,
        bump_stop_gap=GAP, bump_stop_rate=rate, bump_stop_exp=LAM,
    )
    r = run_quarter_car_analysis(p, RoadProfile(profile_type="step", amplitude=amplitude, duration=1.0))
    return p, r


def _stop_energy(d, rate=RATE):
    return rate / LAM * (np.exp(LAM * d) - 1.0) - rate * d


def _energy(p, r, with_stop=True):
    d = np.maximum(0.0, np.abs(r.z_u - r.z_s) - GAP)
    e = (
        0.5 * p.m_s * r.dz_s**2
        + 0.5 * p.m_u * r.dz_u**2
        + 0.5 * p.k_w * (r.z_s - r.z_u) ** 2
        + 0.5 * p.k_t * (r.z_r - r.z_u) ** 2
    )
    if with_stop:
        e = e + _stop_energy(d)
    # Skip the samples before the step.
    i0 = int(np.argmax(np.abs(r.z_r) > 0)) + 2
    return e[i0:], d


def test_bump_stop_conserves_energy_and_matches_tyre_energy_at_mr_1():
    p, r = _run()
    e, d = _energy(p, r)
    expected = 0.5 * p.k_t * STEP**2
    # The stop is doing real work: it must store a meaningful share of the energy.
    assert _stop_energy(d.max()) > 0.2 * expected
    assert np.allclose(e, expected, rtol=2e-3)


def test_energy_check_discriminates_a_dropped_stop_term():
    """Leave the stop out of the energy sum and the check must fail."""
    p, r = _run()
    e, _ = _energy(p, r, with_stop=False)
    expected = 0.5 * p.k_t * STEP**2
    assert not np.allclose(e, expected, rtol=2e-3)


def test_energy_check_discriminates_a_wrong_stop_rate():
    """Energy from a stop twice as stiff as the simulated one must not balance."""
    p, r = _run()
    d = np.maximum(0.0, np.abs(r.z_u - r.z_s) - GAP)
    e, _ = _energy(p, r, with_stop=False)
    i0 = int(np.argmax(np.abs(r.z_r) > 0)) + 2
    wrong = e + _stop_energy(d, rate=2 * RATE)[i0:]
    assert not np.allclose(wrong, 0.5 * p.k_t * STEP**2, rtol=2e-3)


def test_force_is_zero_inside_gap_and_matches_closed_form_outside_at_mr_1():
    p, r = _run()
    travel = np.abs(r.susp_travel)
    d = np.maximum(0.0, travel - GAP)
    inside = travel <= GAP
    assert inside.any() and (~inside).any()
    assert np.all(r.bump_stop_force[inside] == 0.0)
    reference = RATE * (np.exp(LAM * np.minimum(d, 0.05)) - 1.0)
    assert np.allclose(np.abs(r.bump_stop_force[~inside]), reference[~inside], rtol=1e-6, atol=1e-9)


def test_current_convention_at_mr_085_force_is_closed_form_times_mr_squared():
    """
    PINS TODAY'S BEHAVIOUR, DOES NOT BLESS IT.

    At MR != 1 the gap is compared with wheel travel, but the reported force is the
    closed form scaled by MR^2, as if the rate were a spring-axis rate. That is a
    consistent convention only if the rate is spring-axis and the gap is wheel travel.
    Nothing in the repo documents which is intended. This test records what the code
    does so the suite notices when it changes. When the owner rules on the convention,
    this is the test that changes.
    """
    mr = 0.85
    p, r = _run(MR=mr)
    travel = np.abs(r.susp_travel)
    d = np.maximum(0.0, travel - GAP)
    engaged = travel > GAP
    assert engaged.any()
    reference = RATE * (np.exp(LAM * np.minimum(d, 0.05)) - 1.0) * mr**2
    assert np.allclose(np.abs(r.bump_stop_force[engaged]), reference[engaged], rtol=1e-6, atol=1e-9)
