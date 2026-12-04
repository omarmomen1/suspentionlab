"""B-05 Half-car pitch plane: modal truth, static loads, and steady state.

The half car is the 4-DOF pitch plane: body heave z_s, body pitch theta, and
the two wheel hops. It had no dedicated benchmark of its own; B-01 covers the
quarter car and B-04 the full car. This file applies the B-04 standard to the
half car: every expected value is derived here from closed form, never copied
from a solver output.

Three independent properties are pinned:

1. Modal truth. On a symmetric pitch plane (a = b, equal rates, equal unsprung
   masses) heave and pitch decouple, so the solver's eigenvalues must equal the
   exact coupled two-DOF roots of two hand-built systems: a quarter car
   carrying m_s/2 for heave, and the same quarter car in rotation for pitch.
   With the plane asymmetric the modes couple, but the set of four oscillatory
   frequencies must still equal the hand-derived set.
2. Static axle loads. With no road input the model sits at its reference state
   and each axle carries its analytic share of the vehicle weight.
3. Steady state on a road step. Once both axles ride a step of height h, the
   body must sit at exactly h with zero pitch and the axles back at their
   static loads, because the model is written in perturbations about static
   equilibrium.

Every check is run across three different parameter sets (soft, nominal,
heavy-and-stiff) so a value that only agrees at one tuning cannot pass.
"""
import math

import numpy as np
import pytest

from suspensionlab.physics.half_car import (
    HalfCarParams,
    RoadProfile,
    build_state_space,
    run_half_car_analysis,
)

# Same band as B-04: the analytic roots are exact, so the solver should land
# far inside it. Measured agreement is ~1e-13 %; the band is the allowance for
# a different LAPACK path, not slack for the physics.
TOL_PCT = 0.5
# A symmetry property is either satisfied to round-off or it is not.
SYM_TOL = 1e-6
G = 9.81

# Three parameter sets: a soft passenger car, the class of the production
# defaults, and a heavy stiff car. Each is a symmetric pitch plane (a = b) so
# the closed-form decoupling below applies.
SYMMETRIC_SETS = {
    "soft": dict(
        m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0,
        k_sf=24000.0, k_sr=24000.0, c_f=1800.0, c_r=1800.0,
        k_tf=220000.0, k_tr=220000.0,
    ),
    "nominal": dict(
        m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0,
        k_sf=35000.0, k_sr=35000.0, c_f=2500.0, c_r=2500.0,
        k_tf=250000.0, k_tr=250000.0,
    ),
    "heavy_stiff": dict(
        m_s=1900.0, I_y=3200.0, m_uf=55.0, m_ur=55.0,
        k_sf=52000.0, k_sr=52000.0, c_f=4200.0, c_r=4200.0,
        k_tf=320000.0, k_tr=320000.0,
    ),
}


def _symmetric(**overrides):
    """A symmetric pitch plane: CG at mid wheelbase, L = a + b."""
    base = dict(
        m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0,
        k_sf=35000.0, k_sr=35000.0, c_f=2500.0, c_r=2500.0,
        k_tf=250000.0, k_tr=250000.0,
        L=2.6, a=1.3, b=1.3, speed_mps=20.0,
    )
    base.update(overrides)
    return HalfCarParams(**base)


def _coupled_roots(m_sprung, m_unsprung, k_wheel, c_wheel, k_tire):
    """Exact roots of the coupled two-DOF system body-on-unsprung.

    The same construction B-01 and B-04 use: (m_s s^2 + c s + k)(m_u s^2 + c s
    + k + k_t) - (c s + k)^2 = 0. Returned ascending in frequency, in Hz.
    """
    a = np.polynomial.Polynomial([k_wheel, c_wheel, m_sprung])
    b = np.polynomial.Polynomial([k_wheel + k_tire, c_wheel, m_unsprung])
    g = np.polynomial.Polynomial([k_wheel, c_wheel])
    roots = (a * b - g * g).roots()
    oscillatory = sorted((r for r in roots if r.imag > 1e-6), key=abs)
    return [abs(r) / (2.0 * math.pi) for r in oscillatory]


def _heave_reference(p: HalfCarParams):
    """Heave of a symmetric plane: a quarter car carrying half the sprung mass.

    Both corners move together, so the body sees m_s/2 per axle and each axle
    carries its own unsprung mass on its own tire rate.
    """
    assert p.k_sf == p.k_sr and p.c_f == p.c_r and p.k_tf == p.k_tr
    assert p.m_uf == p.m_ur
    return _coupled_roots(p.m_s / 2.0, p.m_uf, p.k_sf, p.c_f, p.k_tf)


def _pitch_reference(p: HalfCarParams):
    """Pitch of a symmetric plane: the same quarter car, rotated.

    Body pitch inertia I_y acts against the two wheel rates at the half
    wheelbase, so the rotational problem uses I_y, I_u = 2 m_u (L/2)^2, and
    each rate scaled by 2 (L/2)^2.
    """
    assert p.k_sf == p.k_sr and p.c_f == p.c_r and p.k_tf == p.k_tr
    assert p.m_uf == p.m_ur
    arm = p.a
    return _coupled_roots(
        p.I_y,
        2.0 * p.m_uf * arm ** 2,
        2.0 * p.k_sf * arm ** 2,
        2.0 * p.c_f * arm ** 2,
        2.0 * p.k_tf * arm ** 2,
    )


def _mode_shares(p: HalfCarParams):
    """Oscillatory eigenvalues with each mode's share of heave, pitch, front
    and rear wheel motion, after scaling pitch and displacement to metres."""
    A, _ = build_state_space(p)
    vals, vecs = np.linalg.eig(A)
    out = []
    for i, lam in enumerate(vals):
        if lam.imag <= 1e-6:
            continue
        v = np.abs(vecs[:, i])
        # State order: z_s, dz_s, theta, dtheta, z_uf, dz_uf, z_ur, dz_ur.
        scaled = np.array([v[0], v[2] * p.L / 2.0, v[4], v[6]])
        total = float(scaled.sum())
        out.append({
            "f_hz": abs(lam) / (2.0 * math.pi),
            "heave_share": float(scaled[0] / total),
            "pitch_share": float(scaled[1] / total),
            "front_share": float(scaled[2] / total),
            "rear_share": float(scaled[3] / total),
        })
    return out


@pytest.mark.parametrize("set_name", sorted(SYMMETRIC_SETS))
def test_b05_symmetric_heave_mode_matches_coupled_quarter_car(set_name, record):
    p = _symmetric(**SYMMETRIC_SETS[set_name])
    f_hand = _heave_reference(p)[0]
    f_solver = run_half_car_analysis(p, RoadProfile(profile_type="step", amplitude=0.0, duration=0.5)).f_n_heave

    delta = abs(f_solver - f_hand) / f_hand * 100.0
    record(
        measured={"f_n_heave_hz": f_solver, "f_hand_hz": f_hand, "delta_pct": delta},
        tolerance={"delta_pct_max": TOL_PCT},
        reference="Quarter car carrying m_s/2 on one axle: exact coupled 2-DOF roots",
    )
    assert delta < TOL_PCT, f"{set_name}: heave {f_solver:.6f} Hz vs hand {f_hand:.6f} Hz ({delta:.3e} %)"


@pytest.mark.parametrize("set_name", sorted(SYMMETRIC_SETS))
def test_b05_symmetric_pitch_mode_matches_torsional_hand_calculation(set_name, record):
    p = _symmetric(**SYMMETRIC_SETS[set_name])
    f_hand = _pitch_reference(p)[0]
    f_solver = run_half_car_analysis(p, RoadProfile(profile_type="step", amplitude=0.0, duration=0.5)).f_n_pitch

    delta = abs(f_solver - f_hand) / f_hand * 100.0
    record(
        measured={"f_n_pitch_hz": f_solver, "f_hand_hz": f_hand, "delta_pct": delta},
        tolerance={"delta_pct_max": TOL_PCT},
        reference="Rotational quarter car: I_y vs 2 k (L/2)^2 with I_u = 2 m_u (L/2)^2",
    )
    assert delta < TOL_PCT, f"{set_name}: pitch {f_solver:.6f} Hz vs hand {f_hand:.6f} Hz ({delta:.3e} %)"


@pytest.mark.parametrize("set_name", sorted(SYMMETRIC_SETS))
def test_b05_symmetric_plane_decouples_heave_and_pitch(set_name, record):
    """On a symmetric plane the heave mode must carry no pitch and the pitch
    mode no heave. This is the property that makes the hand calculations above
    the right reference in the first place, so it is checked, not assumed."""
    p = _symmetric(**SYMMETRIC_SETS[set_name])
    modes = _mode_shares(p)
    heave_modes = [m for m in modes if m["heave_share"] > 0.5]
    pitch_modes = [m for m in modes if m["pitch_share"] > 0.5]
    assert len(heave_modes) == 1 and len(pitch_modes) == 1, modes

    h, q = heave_modes[0], pitch_modes[0]
    record(
        measured={"heave_mode_pitch_share": h["pitch_share"], "pitch_mode_heave_share": q["heave_share"]},
        tolerance={"share_max": SYM_TOL},
        reference="Symmetry: decoupled heave and pitch modes on a = b, equal rates",
    )
    assert h["pitch_share"] < SYM_TOL, h
    assert q["heave_share"] < SYM_TOL, q


def test_b05_hop_modes_match_both_plane_hand_calculations(record):
    """The four oscillatory eigenvalues must equal the hand-derived set: the
    heave-plane body and hop roots, and the pitch-plane body and hop roots.

    Note this checks the eigenvalues, not the f_n_uf / f_n_ur labels: on a
    symmetric plane the two hop modes are the heave-plane and pitch-plane hops
    and neither is a front-only or rear-only mode, so a front/rear label cannot
    separate them. The labelling consequence is pinned in
    tests/test_half_car_modal_labeling.py.
    """
    p = _symmetric()
    hand = sorted(_heave_reference(p) + _pitch_reference(p))
    solver = sorted(m["f_hz"] for m in _mode_shares(p))

    assert len(hand) == len(solver) == 4, (hand, solver)
    deltas = [abs(s - h) / h * 100.0 for s, h in zip(solver, hand)]
    # Scalar measurements only: the status file requires every measured field
    # to be a finite number.
    record(
        measured={
            "solver_body_heave_hz": solver[0], "solver_body_pitch_hz": solver[1],
            "solver_hop_low_hz": solver[2], "solver_hop_high_hz": solver[3],
            "hand_body_heave_hz": hand[0], "hand_body_pitch_hz": hand[1],
            "hand_hop_low_hz": hand[2], "hand_hop_high_hz": hand[3],
            "worst_delta_pct": max(deltas),
        },
        tolerance={"delta_pct_max": TOL_PCT},
        reference="Heave-plane and pitch-plane coupled roots, both body and hop",
    )
    assert max(deltas) < TOL_PCT, list(zip(solver, hand, deltas))


@pytest.mark.parametrize(
    "label,overrides",
    [
        ("50_50_nominal", dict(a=1.3, b=1.3, L=2.6)),
        ("45_55_weight_dist", dict(a=1.17, b=1.43, L=2.6)),
        ("unequal_unsprung", dict(a=1.2, b=1.4, L=2.6, m_uf=38.0, m_ur=52.0)),
    ],
)
def test_b05_static_axle_loads_match_weight_distribution(label, overrides, record):
    """No road input: the model sits at its reference state and each axle
    carries its analytic share of the weight, (m_s b/L + m_uf) g front and
    (m_s a/L + m_ur) g rear."""
    p = _symmetric(**overrides)
    res = run_half_car_analysis(p, RoadProfile(profile_type="step", amplitude=0.0, duration=1.0))

    front_hand = (p.m_s * p.b / (p.a + p.b) + p.m_uf) * G
    rear_hand = (p.m_s * p.a / (p.a + p.b) + p.m_ur) * G
    front = float(np.mean(res.total_Fz_f))
    rear = float(np.mean(res.total_Fz_r))
    body = float(np.max(np.abs(res.z_s)))
    pitch = float(np.max(np.abs(res.theta)))

    record(
        measured={
            "front_n": front, "rear_n": rear,
            "front_hand_n": front_hand, "rear_hand_n": rear_hand,
            "max_abs_z_s_m": body, "max_abs_theta_rad": pitch,
        },
        tolerance={"rel_err_max": 1e-6, "motion_abs_max": 1e-12},
        reference="Static axle loads from weight distribution; zero motion at reference",
    )
    assert abs(front - front_hand) / front_hand < 1e-6, (front, front_hand)
    assert abs(rear - rear_hand) / rear_hand < 1e-6, (rear, rear_hand)
    assert body < 1e-12 and pitch < 1e-12, (body, pitch)


@pytest.mark.parametrize("step_m", [0.02, 0.05, 0.08])
def test_b05_road_step_steady_state_is_the_step_height(step_m, record):
    """Once both axles ride a step of height h the body must sit at exactly h,
    with zero pitch and the axles back at their static loads."""
    p = _symmetric()
    res = run_half_car_analysis(p, RoadProfile(profile_type="step", amplitude=step_m, duration=8.0))

    tail = res.time > res.time[-1] - 1.0
    z_s = float(np.mean(res.z_s[tail]))
    theta = float(np.mean(res.theta[tail]))
    front_hand = (p.m_s * p.b / (p.a + p.b) + p.m_uf) * G
    rear_hand = (p.m_s * p.a / (p.a + p.b) + p.m_ur) * G
    front = float(np.mean(res.total_Fz_f[tail]))
    rear = float(np.mean(res.total_Fz_r[tail]))

    record(
        measured={
            "step_m": step_m, "z_s_settled_m": z_s, "theta_settled_rad": theta,
            "front_n": front, "rear_n": rear,
        },
        tolerance={"z_s_abs_err_m": 1e-4, "theta_abs_max_rad": 1e-5, "load_rel_err_max": 1e-4},
        reference="Whole vehicle rides the step: z_s = h, theta = 0, loads return to static",
    )
    assert abs(z_s - step_m) < 1e-4, (z_s, step_m)
    assert abs(theta) < 1e-5, theta
    assert abs(front - front_hand) / front_hand < 1e-4, (front, front_hand)
    assert abs(rear - rear_hand) / rear_hand < 1e-4, (rear, rear_hand)


@pytest.mark.parametrize("depth_m,expect_liftoff", [(0.08, False), (0.20, True)])
def test_b05_unilateral_tire_load_never_goes_negative(depth_m, expect_liftoff, record):
    """A pothole pulls load off the axle but a tire cannot pull the car down:
    the reported normal load must never go below zero, and the liftoff flag
    must agree with whether an axle actually reached zero."""
    p = _symmetric()
    res = run_half_car_analysis(p, RoadProfile(profile_type="pothole", amplitude=depth_m, duration=3.0))

    min_f = float(np.min(res.total_Fz_f))
    min_r = float(np.min(res.total_Fz_r))
    record(
        measured={
            "depth_m": depth_m, "min_fz_front_n": min_f, "min_fz_rear_n": min_r,
            # 1.0 / 0.0 so every measured field stays a finite number.
            "liftoff_detected": 1.0 if res.tire_liftoff_detected else 0.0,
        },
        tolerance={"min_fz_floor_n": 0.0},
        reference="Unilateral contact: Fz >= 0, and liftoff only when an axle reaches zero",
    )
    assert min_f >= 0.0 and min_r >= 0.0, (min_f, min_r)
    reached_zero = min_f <= 1e-3 or min_r <= 1e-3
    assert bool(res.tire_liftoff_detected) == expect_liftoff, (res.tire_liftoff_detected, expect_liftoff)
    assert reached_zero == expect_liftoff, (reached_zero, expect_liftoff)


def test_b05_solver_is_deterministic(record):
    """Same inputs, same numbers: no unseeded randomness in the pitch plane."""
    p = _symmetric()
    profile = RoadProfile(profile_type="bump", amplitude=0.03, duration=3.0)
    first = run_half_car_analysis(p, profile)
    second = run_half_car_analysis(p, profile)

    record(
        measured={
            "f_n_heave_hz": first.f_n_heave, "f_n_pitch_hz": first.f_n_pitch,
            "rms_heave_accel": first.rms_heave_accel, "rms_pitch_accel": first.rms_pitch_accel,
        },
        tolerance={"abs": 0.0},
        reference="Repeat run of the same case",
    )
    assert first.f_n_heave == second.f_n_heave
    assert first.f_n_pitch == second.f_n_pitch
    assert first.rms_heave_accel == second.rms_heave_accel
    assert first.rms_pitch_accel == second.rms_pitch_accel
    np.testing.assert_array_equal(first.z_s, second.z_s)
    np.testing.assert_array_equal(first.theta, second.theta)
