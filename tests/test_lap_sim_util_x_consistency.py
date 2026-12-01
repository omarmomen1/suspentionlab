"""Longitudinal tyre utilisation must be measured against the same envelope the solver applies.

The forward pass limits acceleration with lookup_ax_accel(v_prev, ay_prev) at the START speed of each
step. The telemetry used lookup_ax_accel(v_end, 0.0): the end-of-step speed (lower available force on a
power-limited acceleration) and zero lateral load. A car accelerating exactly at the solver limit therefore
reported utilisation above 1 (about 1.06 on the synthetic 2.6 km layout). Independent check: with the
solver limit as the reference, no accelerating station can exceed 1 beyond numerical noise.
"""
import json
import math

import numpy as np

from suspensionlab.physics import lap_sim as L


def _track():
    ds, n = 5.0, 520
    corners = [(350, 90, 60), (700, 70, 35), (1000, 120, 110), (1400, 60, 45), (1750, 100, 150), (2100, 80, 70), (2400, 50, 30)]
    d, k = [], []
    for i in range(n):
        s = i * ds
        kk = 0.0
        for c, h, r in corners:
            x = abs(s - c)
            if x < h:
                kk += (1 / r) * 0.5 * (1 + math.cos(math.pi * x / h))
        d.append(s)
        k.append(round(kk, 6))
    return L.parse_track_from_curvature(d, k)


def test_accelerating_stations_never_exceed_solver_limit():
    r = L.simulate_lap(track=_track())
    ux = np.asarray(r.tire_utilization_x)
    long_g = np.asarray(r.longitudinal_g)
    accel = long_g > 1e-3
    assert accel.sum() > 50
    assert float(ux[accel].max()) <= 1.0 + 1e-6, float(ux[accel].max())


def test_pure_lateral_utilisation_unchanged():
    r = L.simulate_lap(track=_track())
    assert float(np.asarray(r.tire_utilization_y).max()) <= 1.02


def _wet_track(mu=0.6):
    ds, n = 5.0, 520
    corners = [(350, 90, 60), (700, 70, 35), (1000, 120, 110), (1400, 60, 45), (1750, 100, 150), (2100, 80, 70), (2400, 50, 30)]
    d, k = [], []
    for i in range(n):
        s = i * ds
        kk = 0.0
        for c, h, r in corners:
            x = abs(s - c)
            if x < h:
                kk += (1 / r) * 0.5 * (1 + math.cos(math.pi * x / h))
        d.append(s)
        k.append(round(kk, 6))
    return L.parse_track_from_curvature(d, k, surface_mus=[mu] * n)


def test_braking_stations_never_exceed_solver_limit():
    r = L.simulate_lap(track=_track())
    ux = np.asarray(r.tire_utilization_x)
    long_g = np.asarray(r.longitudinal_g)
    braking = long_g < -1e-3
    assert braking.sum() > 50
    assert float(ux[braking].max()) <= 1.0 + 1e-6, float(ux[braking].max())


def test_braking_utilisation_reaches_one_on_low_grip_surface():
    # The solver drives the car to the brake envelope. On a 0.6-mu track the old reference
    # (zero lateral load, no surface grip, no gradient) read the limit as 0.6, telling the
    # engineer 40% of braking capacity was unused. The reference must include surface_mu.
    r = L.simulate_lap(track=_wet_track(0.6))
    ux = np.asarray(r.tire_utilization_x)
    long_g = np.asarray(r.longitudinal_g)
    braking = long_g < -1e-3
    assert braking.sum() > 50
    assert float(ux[braking].max()) >= 0.99, float(ux[braking].max())
