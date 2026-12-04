"""
Lateral load transfer must equal the rigid-body reference m * a_y * h / t.

Derivation (steady cornering, no aero, no longitudinal accel): the inertial
lateral force m*a_y acts at the CG height h above the ground and is reacted at
the contact patches. Taking moments about the roll axis on the ground, the sum
over axles of (Fz_outer - Fz_inner) * t_axle / 2 must equal m * a_y * h.

An axle carrying a share s of the roll moment moves dFz_axle = s*m*a_y*h/t_axle
from its inner wheel to its outer wheel: the outer wheel gains dFz_axle and the
inner wheel loses dFz_axle, so (outer - inner) = 2 * dFz_axle. These tests pin
that convention for the QSS lap sim and for ApexSim.
"""
import pytest

from suspensionlab.physics import lap_sim as ls

G = 9.81


def _roll_moment(loads, tf, tr):
    fl, fr, rl, rr = loads
    return (fr - fl) * tf / 2.0 + (rr - rl) * tr / 2.0


def test_lap_sim_total_lateral_transfer_equals_m_ay_h_over_t():
    m, h, t, L = 1500.0, 0.55, 1.50, 2.70
    mp = ls.MassProperties(total_mass=m, h_cog=h, wheelbase=L, cog_dist_front=L * 0.5,
                           track_front=t, track_rear=t)
    veh = ls.LapSimVehicle(mass_props=mp)
    ay = 1.0 * G
    w0 = veh.wheel_loads(0.0, 0.0, 0.0)
    w1 = veh.wheel_loads(0.0, 0.0, ay)
    # outer-wheel gain summed over both axles (inner loses the same amount)
    outer_gain = (w1[1] - w0[1]) + (w1[3] - w0[3])
    inner_loss = (w0[0] - w1[0]) + (w0[2] - w1[2])
    ref = m * ay * h / t
    assert outer_gain == pytest.approx(ref, rel=1e-6)
    assert inner_loss == pytest.approx(ref, rel=1e-6)


def test_lap_sim_roll_moment_balance_unequal_tracks():
    m, h, L = 1500.0, 0.55, 2.70
    tf, tr = 1.55, 1.45
    mp = ls.MassProperties(total_mass=m, h_cog=h, wheelbase=L, cog_dist_front=L * 0.5,
                           track_front=tf, track_rear=tr)
    veh = ls.LapSimVehicle(mass_props=mp)
    ay = 0.8 * G
    loads = veh.wheel_loads(0.0, 0.0, ay)
    assert _roll_moment(loads, tf, tr) == pytest.approx(m * ay * h, rel=1e-6)
