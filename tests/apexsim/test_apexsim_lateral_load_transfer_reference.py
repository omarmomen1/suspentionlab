"""ApexSim lateral load transfer must equal the rigid-body reference m*a_y*h/t.

Same derivation and convention as tests/test_lap_sim_lateral_load_transfer_reference.py:
the outer wheel of an axle gains, and the inner wheel loses, s*m*a_y*h/t_axle,
so the sum of axle moments (Fz_outer - Fz_inner)*t/2 equals m*a_y*h.
"""
import pytest

G = 9.81


def _roll_moment(loads, tf, tr):
    fl, fr, rl, rr = loads
    return (fr - fl) * tf / 2.0 + (rr - rl) * tr / 2.0


def test_apexsim_corner_loads_roll_moment_balance(fsae_engine, fsae_manifest):
    eng = fsae_engine
    c = eng._constants(fsae_manifest)
    ay = 1.2 * G
    lltd = 0.55
    base = eng._corner_loads(c, 0, 0.0, 0.0, 0.0, lltd)
    loads = eng._corner_loads(c, 0, 0.0, ay, 0.0, lltd)
    ref = c["mass"] * ay * c["h"]
    assert _roll_moment(loads, c["track_f"], c["track_r"]) == pytest.approx(ref, rel=1e-6)
    # outer-wheel gain, each axle, equals its share of m*a_y*h/t
    assert loads[1] - base[1] == pytest.approx(lltd * ref / c["track_f"], rel=1e-6)
    assert loads[3] - base[3] == pytest.approx((1 - lltd) * ref / c["track_r"], rel=1e-6)


def test_apexsim_wheel_lift_moves_unmet_roll_moment_to_other_axle(fsae_engine, fsae_manifest):
    eng = fsae_engine
    c = eng._constants(fsae_manifest)
    lltd = 0.9
    m, h = c["mass"], c["h"]
    # pick a_y so the front axle's share exceeds half its own load but the rear can absorb the rest
    weight = m * eng._az_at(0, 0.0)  # node-0 vertical load incl. any grade/banking
    n_front = weight * c["wdf"]
    ay = 1.2 * (n_front / 2.0) * c["track_f"] / (lltd * m * h)
    loads = eng._corner_loads(c, 0, 0.0, ay, 0.0, lltd)
    fl, fr, rl, rr = loads
    assert min(loads) >= -1e-9
    assert fl == pytest.approx(0.0, abs=1e-6)
    assert fl + fr == pytest.approx(weight * c["wdf"], rel=1e-9)
    assert rl + rr == pytest.approx(weight * (1.0 - c["wdf"]), rel=1e-9)
    assert _roll_moment(loads, c["track_f"], c["track_r"]) == pytest.approx(m * ay * h, rel=1e-9)
    assert rl > 0.0
