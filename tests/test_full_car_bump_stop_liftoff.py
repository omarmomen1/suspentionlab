"""
Full-car bump stops and tyre liftoff: hand-derived references, per corner.

The stops and the liftoff clamp are per corner here (FL, FR, RL, RR), with the stop
constants set per axle and the static tyre load set per axle. Every check names its
corner and axle.

BUMP STOPS (energy). No dampers, no tyre damping, no anti-roll bar, contact loss off.
A step of A applied to ONE corner puts 1/2 k_t(corner) A^2 into that corner's tyre
spring, and that is the constant total energy. The sum runs over all four corners:

    E = 1/2 m_s v_s^2 + 1/2 I_y w_y^2 + 1/2 I_x w_x^2
        + sum over corners i of [ 1/2 m_u,i v_i^2 + 1/2 k_s,i (MR z_rel_i)^2
                                  + 1/2 k_t,i (z_r,i - z_u,i)^2 + E_stop,i ]
    E_stop(d) = (k/lam)(exp(lam d) - 1) - k d,  d = |MR z_rel| - gap

z_rel_i is sprung minus unsprung height at corner i, from the chassis kinematics
z_s -+ a theta, +- tw/2 phi. The gap and the rate are on SPRING-AXIS travel (wheel travel
x MR) in this model. The ODE is integrated here, tightly, through the model's own
right-hand side, because the public result does not expose wheel velocities.

TYRE LIFTOFF (onset and the clamp only). With c_t = 0 and all four corners dropped by A,
each tyre force is k_t A at the first sample after the drop, before anything moves:

    W_front corner = (m_s b / (2 L) + m_uf) g     W_rear corner = (m_s a / (2 L) + m_ur) g
    Fz = W - k_t A  (clamped at 0), per corner, from that corner's own W and k_t.

SCOPE. Onset and the clamp only. After liftoff the wheel has the spring preload and its
own weight and no ground, and the default stop rate is 0 with no separate droop limit, so
nothing arrests it. Liftoff duration and re-contact are not physical for a
default-parameter run. Modelling a droop limit is the owner's scope call. Also note: the
per-corner clamp at the first sample is exact, but "a corner below threshold never lifts
later" is a property observed here, not derived, because the four corners couple through
the chassis.
"""

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from suspensionlab.physics import full_car as fc
from suspensionlab.physics.full_car import FourCornerRoadProfile, FullCarParams, run_full_car_analysis

G = 9.81
LAM = 40.0
RATE = 100000.0
GAP = 0.015
STEP = 0.06
CORNERS = ("FL", "FR", "RL", "RR")


def _params(front_rate=0.0, rear_rate=0.0, MR=1.0, contact_loss=False, dampers=False, **over):
    base = dict(
        m_s=1200.0, I_x=500.0, I_y=1800.0, m_uf=40.0, m_ur=45.0,
        k_sf=30000.0, k_sr=35000.0, c_f=2500.0 if dampers else 0.0, c_r=3000.0 if dampers else 0.0,
        k_arb_f=0.0, k_arb_r=0.0, k_tf=250000.0, k_tr=260000.0,
        L=2.6, a=1.2, b=1.4, tw_f=1.6, tw_r=1.55, speed_mps=0.0,
        MR_f=MR, MR_r=MR, enable_contact_loss=contact_loss,
        bump_stop_comp_f=GAP, bump_stop_ext_f=-GAP, bump_stop_rate_f=front_rate, bump_stop_exp_f=LAM,
        bump_stop_comp_r=GAP, bump_stop_ext_r=-GAP, bump_stop_rate_r=rear_rate, bump_stop_exp_r=LAM,
    )
    base.update(over)
    return FullCarParams(**base)


def _corner_loads(p):
    L = p.a + p.b
    w_f = (p.m_s * p.b / (2.0 * L) + p.m_uf) * G
    w_r = (p.m_s * p.a / (2.0 * L) + p.m_ur) * G
    return {"FL": (w_f, p.k_tf), "FR": (w_f, p.k_tf), "RL": (w_r, p.k_tr), "RR": (w_r, p.k_tr)}


def _stop(z_spring, rate):
    d = np.maximum(0.0, np.abs(z_spring) - GAP)
    return rate / LAM * (np.exp(LAM * d) - 1.0) - rate * d


def _integrate_one_corner(p, stepped):
    u = np.zeros((2, 4))
    u[:, CORNERS.index(stepped)] = STEP
    t = np.linspace(0.0, 1.0, 4001)
    s = solve_ivp(fc._full_car_ode_wrapper, (0.0, 1.0), np.zeros(14), t_eval=t,
                  args=(np.array([0.0, 2.0]), u, p.to_array()), method="DOP853", rtol=1e-10, atol=1e-12)
    assert s.success
    return s.y, u[0]


def _total_energy(p, y, road, MR, stops=True, stop_rate_override=None):
    z_s, th, ph, zufl, zufr, zurl, zurr, dz_s, dth, dph, dufl, dufr, durl, durr = y
    z_sprung = {
        "FL": z_s - p.a * th + p.tw_f / 2 * ph, "FR": z_s - p.a * th - p.tw_f / 2 * ph,
        "RL": z_s + p.b * th + p.tw_r / 2 * ph, "RR": z_s + p.b * th - p.tw_r / 2 * ph,
    }
    z_u = dict(zip(CORNERS, (zufl, zufr, zurl, zurr)))
    v_u = dict(zip(CORNERS, (dufl, dufr, durl, durr)))
    m_u = {"FL": p.m_uf, "FR": p.m_uf, "RL": p.m_ur, "RR": p.m_ur}
    k_s = {"FL": p.k_sf, "FR": p.k_sf, "RL": p.k_sr, "RR": p.k_sr}
    rates = dict(zip(CORNERS, stop_rate_override or (p.bump_stop_rate_f, p.bump_stop_rate_f, p.bump_stop_rate_r, p.bump_stop_rate_r)))
    loads = _corner_loads(p)
    e = 0.5 * p.m_s * dz_s**2 + 0.5 * p.I_y * dth**2 + 0.5 * p.I_x * dph**2
    stop_by_corner = {}
    for i, c in enumerate(CORNERS):
        z_spring = (z_sprung[c] - z_u[c]) * MR
        e = e + 0.5 * m_u[c] * v_u[c] ** 2 + 0.5 * k_s[c] * z_spring**2 + 0.5 * loads[c][1] * (road[i] - z_u[c]) ** 2
        stop_by_corner[c] = _stop(z_spring, rates[c])
        if stops:
            e = e + stop_by_corner[c]
    return e, stop_by_corner


@pytest.mark.parametrize(
    "stepped, front_rate, rear_rate, loaded_corner",
    [("FL", RATE, 0.0, "FL"), ("RR", 0.0, RATE, "RR"), ("FL", RATE, RATE, "FL"), ("RL", RATE, RATE, "RL")],
)
def test_bump_stops_conserve_energy_with_one_corner_dropped(stepped, front_rate, rear_rate, loaded_corner):
    """Step on corner `stepped`; stops on the front axle (FL, FR) at `front_rate`, rear axle (RL, RR) at `rear_rate`."""
    p = _params(front_rate, rear_rate)
    y, road = _integrate_one_corner(p, stepped)
    expected = 0.5 * _corner_loads(p)[stepped][1] * STEP**2
    e, by_corner = _total_energy(p, y, road, MR=1.0)
    # The stop at the stepped corner stores a real share (no passing on a stop that never engages).
    assert by_corner[loaded_corner].max() > 0.1 * expected
    assert np.allclose(e, expected, rtol=1e-4)


def test_energy_check_discriminates_dropped_stops_and_the_wrong_axle():
    p = _params(RATE, 0.0)
    y, road = _integrate_one_corner(p, "FL")
    expected = 0.5 * p.k_tf * STEP**2
    dropped, _ = _total_energy(p, y, road, MR=1.0, stops=False)
    assert not np.allclose(dropped, expected, rtol=1e-4)
    wrong_axle, _ = _total_energy(p, y, road, MR=1.0, stop_rate_override=(0.0, 0.0, RATE, RATE))
    assert not np.allclose(wrong_axle, expected, rtol=1e-4)


def test_current_convention_at_mr_085_gap_and_rate_are_on_spring_axis_travel():
    """
    PINS TODAY'S BEHAVIOUR, DOES NOT BLESS IT.

    At MR != 1 the full-car stop compares its gap with SPRING-AXIS travel (wheel travel x
    MR) and applies the force at the wheel times MR. The energy balance closes with the
    stop potential written in spring-axis travel, which is what this test asserts at
    MR = 0.85. The quarter-car instead compares the gap with wheel travel and scales the
    force by MR^2. The two models agree at MR = 1 and differ otherwise, and nothing
    documents which convention is intended. The owner needs to rule on it, and this is
    the test that changes when he does.
    """
    mr = 0.85
    p = _params(RATE, 0.0, MR=mr)
    y, road = _integrate_one_corner(p, "FL")
    expected = 0.5 * p.k_tf * STEP**2
    e, by_corner = _total_energy(p, y, road, MR=mr)
    assert by_corner["FL"].max() > 0.1 * expected
    assert np.allclose(e, expected, rtol=1e-4)


@pytest.mark.parametrize("corner", CORNERS)
def test_stop_force_is_zero_inside_gap_and_matches_closed_form_outside_per_corner(corner):
    """Evaluate the stop at one corner at rest via the model's own right-hand side at MR = 1."""
    p = _params(RATE, RATE)
    rate = RATE
    idx = CORNERS.index(corner)

    def accel_unsprung(delta):
        # Put only this wheel at height `delta` above the (level) chassis: z_u = delta, road level at that wheel's tyre.
        y = np.zeros(14)
        y[3 + idx] = delta
        u = np.zeros((2, 4))
        u[:, idx] = delta  # zero tyre force: road at the wheel's own height
        out = fc._full_car_ode_wrapper(0.0, y, np.array([0.0, 2.0]), u, p.to_array())
        return out[10 + idx]

    k_s = p.k_sf if corner in ("FL", "FR") else p.k_sr
    m_u = p.m_uf if corner in ("FL", "FR") else p.m_ur

    def expected_wheel_force(delta):
        # Compression delta: spring pushes the wheel DOWN (k_s * delta), the stop adds, both on the wheel.
        d = max(0.0, abs(delta) - GAP)
        stop = rate * (np.exp(LAM * d) - 1.0) if d > 0 else 0.0
        return -(k_s * delta + np.sign(delta) * stop)

    # z_rel = z_s - z_u = -delta; the suspension force on the wheel is F_susp; check the wheel acceleration.
    for delta in (0.5 * GAP, GAP):
        assert accel_unsprung(delta) * m_u == pytest.approx(expected_wheel_force(delta), rel=1e-9, abs=1e-9)
    for d in (0.001, 0.01, 0.03):
        for sign in (+1, -1):
            delta = sign * (GAP + d)
            assert accel_unsprung(delta) * m_u == pytest.approx(expected_wheel_force(delta), rel=1e-9)


def test_current_behaviour_stop_force_stops_growing_beyond_50mm_of_stop_travel():
    """
    PINS TODAY'S BEHAVIOUR, DOES NOT BLESS IT. Same as the half-car: past 50 mm beyond the
    gap the stop force is held at its 50 mm value (the stop stops getting stiffer), where
    the quarter-car continues linearly. Nothing documents which is intended.
    """
    p = _params(RATE, RATE)

    def wheel_force(delta):
        y = np.zeros(14)
        y[3] = delta
        u = np.zeros((2, 4))
        u[:, 0] = delta
        return fc._full_car_ode_wrapper(0.0, y, np.array([0.0, 2.0]), u, p.to_array())[10] * p.m_uf

    spring_extra = -p.k_sf * 0.03
    assert wheel_force(GAP + 0.08) - wheel_force(GAP + 0.05) == pytest.approx(spring_extra, rel=1e-9)


# ---------------------------------------------------------------- liftoff

def _drop_all(p, amplitude):
    t = np.concatenate([np.arange(0.0, 0.2, 0.01), [0.2, 0.2 + 1e-6], 0.2 + np.arange(1, 100) * 0.01])
    z = np.where(t >= 0.2 + 1e-6, -amplitude, np.where(t > 0.2, -amplitude * (t - 0.2) / 1e-6, 0.0))
    r = run_full_car_analysis(p, FourCornerRoadProfile(t, z, z, z, z))
    i0 = int(np.argmax(np.asarray(r.z_rfl) <= -amplitude * (1 - 1e-6)))
    return r, i0


def _states(r, corner):
    return getattr(r, "contact_states_" + corner.lower())


def _corner_fz(p, r, corner):
    w, k = _corner_loads(p)[corner]
    z_u = np.asarray(getattr(r, "z_u" + corner.lower()))
    z_r = np.asarray(getattr(r, "z_r" + corner.lower()))
    return np.maximum(0.0, w + k * (z_r - z_u))


def test_corner_thresholds_differ_front_to_rear_and_each_corner_uses_its_own_load():
    p = _params(contact_loss=True, dampers=True)
    loads = _corner_loads(p)
    thr_f = loads["FL"][0] / loads["FL"][1]
    thr_r = loads["RL"][0] / loads["RL"][1]
    assert thr_r < thr_f
    amplitude = 0.5 * (thr_f + thr_r)
    r, i0 = _drop_all(p, amplitude)
    for c in ("RL", "RR"):  # above their threshold: first sample is liftoff
        assert "LIFTOFF" in _states(r, c) and _states(r, c).index("LIFTOFF") == i0
        assert _corner_fz(p, r, c)[i0] == pytest.approx(0.0, abs=1e-6)
    for c in ("FL", "FR"):  # below theirs: no liftoff, Fz = W - k_t A at the step sample
        assert "LIFTOFF" not in _states(r, c)
        w, k = loads[c]
        assert _corner_fz(p, r, c)[i0] == pytest.approx(w - k * amplitude, rel=1e-6)
    assert r.tire_liftoff_detected is True


@pytest.mark.parametrize("fraction", [0.3, 0.5, 0.9])
def test_below_every_threshold_min_load_is_w_minus_kt_a_per_corner(fraction):
    p = _params(contact_loss=True, dampers=True)
    loads = _corner_loads(p)
    amplitude = fraction * min(w / k for w, k in loads.values())
    r, i0 = _drop_all(p, amplitude)
    assert r.tire_liftoff_detected is False
    for c, (w, k) in loads.items():
        assert _corner_fz(p, r, c)[i0] == pytest.approx(w - k * amplitude, rel=1e-6)
    assert r.minimum_Fz == pytest.approx(min(w - k * amplitude for w, k in loads.values()), rel=1e-6)


def test_above_every_threshold_all_four_corners_clamp_to_zero_at_the_step():
    p = _params(contact_loss=True, dampers=True)
    amplitude = 1.2 * max(w / k for w, k in _corner_loads(p).values())
    r, i0 = _drop_all(p, amplitude)
    for c in CORNERS:
        assert _states(r, c).index("LIFTOFF") == i0
    assert r.minimum_Fz == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("enable", [True, False])
@pytest.mark.parametrize("corner", CORNERS)
def test_ode_clamp_sets_each_corner_wheel_acceleration_at_the_step(enable, corner):
    """
    The clamp in the equations of motion, per corner. Dropping only this corner's road by
    3 W / k_t with everything at rest, spring and damper forces are zero, so the wheel
    feels only its tyre force: -W_corner when clamped, -k_t A when not.
    """
    p = _params(contact_loss=enable, dampers=True)
    w, k = _corner_loads(p)[corner]
    idx = CORNERS.index(corner)
    amplitude = 3.0 * w / k
    u = np.zeros((2, 4))
    u[:, idx] = -amplitude
    out = fc._full_car_ode_wrapper(0.0, np.zeros(14), np.array([0.0, 2.0]), u, p.to_array())
    m_u = p.m_uf if corner in ("FL", "FR") else p.m_ur
    expected = -(w if enable else k * amplitude) / m_u
    assert out[10 + idx] == pytest.approx(expected, rel=1e-12)
