"""Half-car (pitch plane) checked against closed-form answers, not recorded output.

Every reference below is derived on paper from rigid-body statics or from the characteristic
polynomial of a decoupled model, and is computed inside the test from the parameters. Nothing is
captured from the solver, so a sign error or a factor of two in the solver cannot be locked in.

Convention in half_car.py: z_sf = z_s - a*theta, z_sr = z_s + b*theta, +theta is nose down.
Braking is a_x < 0 and moves load to the front.

Derivations (no road input, steady state, anti-geometry off):
  body heave   :  F_sf + F_sr = 0
  body pitch   : -a*F_sf + b*F_sr + M = 0,  M = -m_s*a_x*h
  => F_sf = -m_s*a_x*h/L = -F_sr           (classic longitudinal load transfer, m a h / L)
  unsprung     :  tyre force = spring force, so the tyre load change equals F_sf at the front
                  and F_sr at the rear.
  deflections  :  springs and tyres in series, theta = (z_sr - z_sf) / L.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.half_car import (
    HalfCarParams,
    build_state_space,
    compute_modal_properties,
    simulate_time_response,
)
from suspensionlab.physics.quarter_car import RoadProfile

G = 9.81
DT = 0.005  # coarse output grid keeps each solve in tens of milliseconds


def _flat(duration: float = 6.0) -> RoadProfile:
    return RoadProfile(profile_type="step", amplitude=0.0, duration=duration)


def _steady_braking(p: HalfCarParams) -> dict:
    return simulate_time_response(p, _flat(), t_eval_dt=DT)


# ── 1. Zero input gives zero response ───────────────────────────────────────────
def test_zero_input_gives_zero_response():
    r = simulate_time_response(HalfCarParams(), _flat(2.0), t_eval_dt=DT)
    for key in ("z_s", "theta", "z_uf", "z_ur", "ddz_s", "ddtheta", "tire_load_f", "tire_load_r"):
        assert np.max(np.abs(r[key])) < 1e-9, key


# ── 2. Static wheel loads: weight and moment balance ────────────────────────────
@pytest.mark.parametrize("a,b", [(1.2, 1.4), (1.3, 1.3), (1.5, 1.1)])
def test_static_wheel_loads_balance_weight_and_moment(a, b):
    p = HalfCarParams(a=a, b=b, L=a + b)
    r = simulate_time_response(p, _flat(0.5), t_eval_dt=DT)
    fzf, fzr = r["total_Fz_f"][-1], r["total_Fz_r"][-1]
    weight = (p.m_s + p.m_uf + p.m_ur) * G
    assert fzf + fzr == pytest.approx(weight, rel=1e-9)
    # Moments about the front contact patch: rear load * L = sprung weight * a + rear unsprung weight * L
    assert fzr * p.L == pytest.approx(p.m_s * G * a + p.m_ur * G * p.L, rel=1e-9)
    # Equal front and rear unsprung mass here, so the heavier axle is the one nearer the CG.
    assert (fzf > fzr) == (a < b) or a == b


# ── 3. Longitudinal load transfer equals m a h / L, in both directions ──────────
@pytest.mark.parametrize("a_x", [-9.0, -4.5, 3.0, 6.0])
def test_steady_longitudinal_load_transfer_is_m_a_h_over_L(a_x):
    p = HalfCarParams(a_x=a_x)
    r = _steady_braking(p)
    dfz = p.m_s * abs(a_x) * p.h_cg / (p.a + p.b)
    sign = -1.0 if a_x > 0 else 1.0  # braking loads the front
    assert r["tire_load_f"][-1] == pytest.approx(sign * dfz, rel=2e-3)
    assert r["tire_load_r"][-1] == pytest.approx(-sign * dfz, rel=2e-3)
    # Load moves between axles, it is not created: front and rear changes cancel.
    assert r["tire_load_f"][-1] + r["tire_load_r"][-1] == pytest.approx(0.0, abs=0.5)


def test_load_transfer_is_linear_in_acceleration():
    f = lambda ax: _steady_braking(HalfCarParams(a_x=ax))["tire_load_f"][-1]
    assert f(-8.0) == pytest.approx(2.0 * f(-4.0), rel=2e-3)
    assert f(0.0) == pytest.approx(0.0, abs=1e-6)


# ── 4. Steady pitch angle from springs and tyres in series ──────────────────────
def test_steady_pitch_angle_matches_series_stiffness_statics():
    p = HalfCarParams(a_x=-6.0)
    r = _steady_braking(p)
    T = p.m_s * abs(p.a_x) * p.h_cg / p.L
    z_uf = -T / p.k_tf          # front tyre compressed by the extra load
    z_ur = +T / p.k_tr          # rear tyre unloaded by the same amount
    z_sf = z_uf - T / p.k_sf    # front spring compressed
    z_sr = z_ur + T / p.k_sr    # rear spring extended
    theta = (z_sr - z_sf) / p.L
    assert theta > 0.0, "braking must pitch the nose down (+theta)"
    assert r["theta"][-1] == pytest.approx(theta, rel=2e-3)
    assert r["z_uf"][-1] == pytest.approx(z_uf, rel=2e-3)
    assert r["z_ur"][-1] == pytest.approx(z_ur, rel=2e-3)


# ── 5. Anti-dive changes the spring path, never the tyre load ───────────────────
def test_anti_dive_moves_load_off_the_spring_but_not_off_the_tyre():
    alpha = 0.4
    p0 = HalfCarParams(a_x=-6.0)
    p1 = HalfCarParams(a_x=-6.0, anti_dive_f=alpha)
    r0, r1 = _steady_braking(p0), _steady_braking(p1)
    T = p0.m_s * 6.0 * p0.h_cg / p0.L
    # Tyre loads are fixed by rigid-body statics whatever the suspension geometry.
    assert r1["tire_load_f"][-1] == pytest.approx(r0["tire_load_f"][-1], rel=2e-3)
    # Front spring force falls to (1 - alpha) * T, so the front spring travel scales by (1 - alpha).
    assert r0["susp_travel_f"][-1] == pytest.approx(-T / p0.k_sf, rel=2e-3)
    assert r1["susp_travel_f"][-1] == pytest.approx(-(1.0 - alpha) * T / p0.k_sf, rel=2e-3)


# ── 6. Equal road step on both axles: body follows the road, nothing else moves ─
def test_equal_step_at_both_axles_settles_to_pure_heave():
    amp = 0.03
    p = HalfCarParams()
    r = simulate_time_response(p, RoadProfile(profile_type="step", amplitude=amp, duration=6.0), t_eval_dt=DT)
    assert r["z_s"][-1] == pytest.approx(amp, rel=2e-3)
    assert r["z_uf"][-1] == pytest.approx(amp, rel=2e-3)
    assert r["z_ur"][-1] == pytest.approx(amp, rel=2e-3)
    assert abs(r["theta"][-1]) < 2e-5
    assert abs(r["tire_load_f"][-1]) < 5.0 and abs(r["tire_load_r"][-1]) < 5.0


# ── 7. Linearity: with no nonlinear elements active, response scales with input ─
def test_response_scales_linearly_with_road_amplitude():
    p = HalfCarParams()
    small = simulate_time_response(p, RoadProfile(profile_type="sine", amplitude=0.004, frequency=3.0, duration=2.0), t_eval_dt=DT)
    big = simulate_time_response(p, RoadProfile(profile_type="sine", amplitude=0.008, frequency=3.0, duration=2.0), t_eval_dt=DT)
    for key in ("z_s", "theta", "tire_load_f"):
        assert np.allclose(big[key], 2.0 * small[key], rtol=2e-3, atol=2e-3 * np.max(np.abs(big[key])))


# ── 8. Natural frequencies of a symmetric car, from the characteristic polynomial ─
def _undamped_freqs(M: float, m_u: float, k_s: float, k_t: float) -> list[float]:
    """Exact frequencies [Hz] of body mass M on spring k_s over axle mass m_u on tyre k_t (no damping).
    (M s^2 + k_s)(m_u s^2 + k_s + k_t) - k_s^2 = 0, a quadratic in s^2."""
    roots = np.roots([M * m_u, M * (k_s + k_t) + m_u * k_s, k_s * k_t])
    return sorted(float(np.sqrt(-r.real) / (2.0 * np.pi)) for r in roots)


def _symmetric() -> HalfCarParams:
    return HalfCarParams(m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0, k_sf=30_000.0, k_sr=30_000.0,
                         k_tf=250_000.0, k_tr=250_000.0, c_f=0.0, c_r=0.0, c_tf=0.0, c_tr=0.0,
                         a=1.3, b=1.3, L=2.6)


def test_symmetric_car_decouples_into_heave_and_pitch_quarter_cars():
    p = _symmetric()
    # Heave: each axle carries m_s/2. Pitch: each axle moves a*theta, effective mass I_y / (2 a^2).
    heave = _undamped_freqs(p.m_s / 2.0, p.m_uf, p.k_sf, p.k_tf)
    pitch = _undamped_freqs(p.I_y / (2.0 * p.a ** 2), p.m_uf, p.k_sf, p.k_tf)
    expected = sorted(heave + pitch)
    A, _ = build_state_space(p)
    lam = np.linalg.eigvals(A)
    got = sorted(abs(l) / (2.0 * np.pi) for l in lam if l.imag > 1e-6)
    assert np.allclose(got, expected, rtol=1e-6)


def test_labelled_heave_and_pitch_frequencies_match_closed_form():
    p = _symmetric()
    modal = compute_modal_properties(p)
    heave_body = _undamped_freqs(p.m_s / 2.0, p.m_uf, p.k_sf, p.k_tf)[0]
    pitch_body = _undamped_freqs(p.I_y / (2.0 * p.a ** 2), p.m_uf, p.k_sf, p.k_tf)[0]
    assert modal["f_n_heave"] == pytest.approx(heave_body, rel=1e-4)
    assert modal["f_n_pitch"] == pytest.approx(pitch_body, rel=1e-4)
