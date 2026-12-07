"""
Nonlinear spring and Stribeck friction in the quarter-car right-hand side.

References are worked by hand from the model statement, not recorded from a run.
The ODE is called directly at a chosen state with a flat, still road so exactly
one force acts. Notation: x = [z_s, dz_s, z_u, dz_u], road z_r = 0, MR = motion
ratio, F_w = force referred to the wheel = F_spring * MR.
"""
import numpy as np
import pytest

from suspensionlab.physics.quarter_car import QuarterCarParams, _quarter_car_ode

MS, MU, MR = 300.0, 40.0, 0.8


def _flat(t):
    return np.zeros_like(np.asarray(t, dtype=float))


def _rhs(p, x):
    return _quarter_car_ode(0.0, np.asarray(x, dtype=float), p, _flat, _flat)


# ---------------------------------------------------------------- nonlinear spring
# F(z) = k1 z + k2 z^2 + k3 z^3 with z = (z_s - z_u - z_0) * MR, F_w = F * MR,
# ddz_s = -F_w / m_s, ddz_u = +F_w / m_u (tyre and damper idle at rest, z_u = 0).
K_NL = [20000.0, 5.0e5, 8.0e7]


def _nl(**kw):
    return QuarterCarParams(m_s=MS, m_u=MU, k_s=20000.0, MR=MR, k_s_nl=K_NL, **kw)


def test_cubic_spring_force_at_20mm_compression_of_the_spring_side():
    # z = 0.02 * 0.8 = 0.016. F = 20000*0.016 + 5e5*0.016^2 + 8e7*0.016^3
    #   = 320 + 128 + 327.68 = 775.68 N. F_w = 620.544 N.
    d = _rhs(_nl(), [0.02, 0, 0, 0])
    assert d[1] == pytest.approx(-620.544 / MS, rel=1e-9)   # -2.06848
    assert d[3] == pytest.approx(620.544 / MU, rel=1e-9)


def test_cubic_spring_is_asymmetric_in_the_quadratic_term():
    # z = -0.016: F = -320 + 128 - 327.68 = -519.68 N, F_w = -415.744 N.
    d = _rhs(_nl(), [-0.02, 0, 0, 0])
    assert d[1] == pytest.approx(415.744 / MS, rel=1e-9)
    # Odd part alone would give +2.06848; the quadratic term must pull it down.
    assert abs(d[1]) < 2.06848


def test_static_offset_z0_shifts_the_spring_origin():
    # z_0 = 0.005, z_s = 0.02: z = (0.02 - 0.005) * 0.8 = 0.012.
    # F = 240 + 5e5*1.44e-4 + 8e7*1.728e-6 = 240 + 72 + 138.24 = 450.24 N; F_w = 360.192 N.
    d = _rhs(_nl(z_0=0.005), [0.02, 0, 0, 0])
    assert d[1] == pytest.approx(-360.192 / MS, rel=1e-9)


def test_nonlinear_spring_replaces_the_linear_one_not_adds_to_it():
    # A linear k_s of 20000 would give F_w = k_s MR^2 z = 20000*0.64*0.02 = 256 N.
    # The nonlinear branch must give 620.544 N, not 620.544 + 256.
    d = _rhs(_nl(), [0.02, 0, 0, 0])
    assert d[1] != pytest.approx(-(620.544 + 256.0) / MS, rel=1e-3)


def test_fewer_than_three_coefficients_falls_back_to_the_linear_spring():
    p = QuarterCarParams(m_s=MS, m_u=MU, k_s=20000.0, MR=MR, k_s_nl=[1.0, 2.0])
    d = _rhs(p, [0.02, 0, 0, 0])
    assert d[1] == pytest.approx(-256.0 / MS, rel=1e-9)     # -0.853333


def test_spring_force_zero_at_zero_deflection():
    d = _rhs(_nl(), [0, 0, 0, 0])
    assert d[1] == 0.0 and d[3] == 0.0


# ---------------------------------------------------------------- Stribeck friction
# fric(v) = (Fc + (Fs - Fc) exp(-(v/vs)^2)) tanh(v/0.01) + sigma v, applied as
# fric * MR to the wheel-referred damper force. With c = 0 and only friction
# acting, ddz_s = -fric * MR / m_s, so fric = -m_s ddz_s / MR.
FS, FC, VS, SIG = 100.0, 50.0, 0.01, 200.0


def _fric(v, **kw):
    base = dict(m_s=MS, m_u=MU, k_s=20000.0, c=0.0, MR=MR)
    p = QuarterCarParams(**base, stribeck_fs=FS, stribeck_fc=FC, stribeck_vs=VS,
                         stribeck_sigma=SIG, **kw)
    q = QuarterCarParams(**base)
    d_with = _rhs(p, [0, v, 0, 0])[1]
    d_without = _rhs(q, [0, v, 0, 0])[1]
    return -MS * (d_with - d_without) / MR


def _stribeck_closed_form(v, fs=FS, fc=FC, vs=VS, sigma=SIG):
    """The Stribeck curve written out rather than recorded from a run.

    f(v) = (fc + (fs - fc) * exp(-(v/vs)^2)) * tanh(v / 0.01) + sigma * v
    with the 0.01 m/s tanh smoothing width the solver uses.
    """
    return (fc + (fs - fc) * np.exp(-(v / vs) ** 2)) * np.tanh(v / 0.01) + sigma * v


def test_friction_is_zero_at_rest():
    assert _fric(0.0) == pytest.approx(0.0, abs=1e-9)


def test_friction_at_the_stribeck_velocity():
    # v = vs = 0.01: exp(-1) = 0.367879, tanh(1) = 0.761594, viscous 200*0.01 = 2.
    # (50 + 50*0.367879) * 0.761594 + 2 = 68.3940 * 0.761594 + 2 = 52.0895 + 2 = 54.0895 N.
    assert _fric(0.01) == pytest.approx(_stribeck_closed_form(0.01), abs=1e-6)


def test_friction_dips_below_the_peak_past_the_stribeck_velocity():
    # v = 0.02: exp(-4) = 0.018316, tanh(2) = 0.964028.
    # (50 + 50*0.018316) * 0.964028 + 4 = 50.9158 * 0.964028 + 4 = 49.0842 + 4 = 53.0842 N.
    assert _fric(0.02) == pytest.approx(_stribeck_closed_form(0.02), abs=1e-6)


def test_high_speed_limit_is_coulomb_plus_viscous():
    # v = 1: exp(-10^4) = 0, tanh(100) = 1 -> Fc + sigma v = 50 + 200 = 250 N.
    assert _fric(1.0) == pytest.approx(250.0, rel=1e-9)


def test_viscous_term_is_the_slope_at_high_speed():
    # Between v = 0.5 and 1.0 the only change is sigma * dv = 200 * 0.5 = 100 N.
    assert _fric(1.0) - _fric(0.5) == pytest.approx(100.0, rel=1e-9)


def test_friction_is_odd_in_velocity():
    for v in (0.003, 0.01, 0.04, 0.7):
        assert _fric(-v) == pytest.approx(-_fric(v), rel=1e-9)


def test_friction_is_continuous_through_zero_velocity():
    # Steepest slope is at v = 0: d fric / dv = Fs / 0.01 = 10000 N per m/s
    # (tanh(v/0.01) ~ v/0.01, exp ~ 1), so a 1e-4 m/s step moves at most ~1 N.
    # A sign-function (jump) model would move 2 Fc = 100 N across zero.
    vs = np.arange(-0.05, 0.05 + 1e-12, 1e-4)
    f = np.array([_fric(v) for v in vs])
    assert np.max(np.abs(np.diff(f))) < 2.0
    assert f[np.argmin(np.abs(vs))] == pytest.approx(0.0, abs=1e-6)


def test_friction_peak_is_above_coulomb_and_below_static():
    vs = np.linspace(0.002, 0.05, 97)
    peak = max(_fric(v) - SIG * v for v in vs)       # strip the viscous term
    assert FC < peak < FS                            # about 52.09 N near 0.01 m/s


def test_coulomb_only_branch_saturates_at_the_coulomb_force():
    p = QuarterCarParams(m_s=MS, m_u=MU, k_s=20000.0, c=0.0, MR=MR, coulomb_friction=30.0)
    q = QuarterCarParams(m_s=MS, m_u=MU, k_s=20000.0, c=0.0, MR=MR)
    d = _rhs(p, [0, 1.0, 0, 0])[1] - _rhs(q, [0, 1.0, 0, 0])[1]
    assert -MS * d / MR == pytest.approx(30.0, rel=1e-9)
