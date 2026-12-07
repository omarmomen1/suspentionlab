"""The 14-DOF lap's tyre-utilisation channels must be tyre utilisation.

They used to be the car's own g numbers divided by two constants: 16.0 m/s^2 for the
longitudinal axis and ay_limit (a driver target, 10.0 m/s^2 by default) for the lateral one,
with ax_available and ay_available handed out as those constants repeated for the whole lap.
A lap that pulled 1.164 g longitudinal reported 71% tyre use while the model's own mu_x is
1.10 - 106% of the friction the tyre has.

Run: pytest tests/test_14dof_tire_utilisation.py
"""
import math

import numpy as np
import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicTrackModel,
    DynamicVehicleParams,
    _tyre_peak_forces,
    solve_dynamic_lap,
)
from suspensionlab.physics.magic_formula import TireCoeffs, calc_tire_forces


def _circuit(length_m: float = 600.0) -> DynamicTrackModel:
    distances = np.linspace(0.0, length_m, 121)
    curvatures = np.zeros_like(distances)
    for i, s in enumerate(distances):
        if 150.0 <= s <= 300.0:
            curvatures[i] = 1.0 / 90.0
    return DynamicTrackModel(
        distances=distances,
        curvatures=curvatures,
        elevations=np.zeros_like(distances),
        bank_angles=np.zeros_like(distances),
    )


def test_the_capacity_helper_is_the_models_own_peak_lateral_force():
    """The denominator must be what the tyre can actually make, not a second opinion."""
    coeffs = TireCoeffs()
    for fz in (1000.0, 4000.0, 8000.0):
        _, cap_y = _tyre_peak_forces(fz, 0.0, coeffs, 2.0, 85.0)
        model_peak = max(
            abs(calc_tire_forces(fz, float(a), 0.0, 0.0, coeffs)[1])
            for a in np.linspace(0.0, math.pi / 2.0, 2001)
        )
        assert cap_y == pytest.approx(model_peak, rel=1e-6), f"Fz={fz}"


def test_the_capacity_helper_follows_the_models_longitudinal_peak():
    """The longitudinal Magic Formula peaks just under D_x; the helper is the same D_x."""
    coeffs = TireCoeffs()
    for fz in (4000.0, 8000.0):
        cap_x, _ = _tyre_peak_forces(fz, 0.0, coeffs, 2.0, 85.0)
        model_peak = max(
            abs(calc_tire_forces(fz, 0.0, float(k), 0.0, coeffs)[0])
            for k in np.linspace(0.0, 0.6, 2001)
        )
        assert cap_x == pytest.approx(model_peak, rel=0.03), f"Fz={fz}"


def test_the_capacity_helper_carries_the_thermal_penalty():
    coeffs = TireCoeffs()
    _, warm = _tyre_peak_forces(4000.0, 0.0, coeffs, 2.0, 85.0)
    _, cold = _tyre_peak_forces(4000.0, 0.0, coeffs, 2.0, 40.0)
    assert cold < warm


def test_the_lap_reports_a_capacity_that_changes_with_the_car():
    """ax_available / ay_available must move with load and temperature, not be constants."""
    sim = DynamicLapSimulator(DynamicVehicleParams(), dt_fixed_s=0.001)
    res = solve_dynamic_lap(sim, _circuit(), initial_speed_mps=20.0, max_simulation_time_s=3.0)

    ax = np.asarray(res.ax_available)
    ay = np.asarray(res.ay_available)
    assert ax.size > 1 and ax.size == np.asarray(res.speeds).size
    assert np.ptp(ax) > 0.0, "longitudinal capacity is still a constant"
    assert np.ptp(ay) > 0.0, "lateral capacity is still a constant"
    # and it is a real acceleration-scale number, not a force in newtons
    assert 2.0 < float(np.mean(ay)) < 40.0
    assert 2.0 < float(np.mean(ax)) < 40.0


def test_the_lap_utilisation_is_a_fraction_of_that_capacity():
    sim = DynamicLapSimulator(DynamicVehicleParams(), dt_fixed_s=0.001)
    res = solve_dynamic_lap(sim, _circuit(), initial_speed_mps=20.0, max_simulation_time_s=3.0)

    u_x = np.asarray(res.tire_utilization_x)
    u_y = np.asarray(res.tire_utilization_y)
    u_c = np.asarray(res.tire_utilization_combined)
    assert u_x.size == u_y.size == u_c.size > 1
    assert np.all(np.isfinite(u_x)) and np.all(np.isfinite(u_y)) and np.all(np.isfinite(u_c))
    # the combined number is the worst wheel against its own capacity, so it cannot be
    # below either axis figure at the same sample
    assert np.all(u_c + 1e-9 >= np.maximum(u_x, u_y))


def test_the_laps_capacity_is_the_tyre_models_capacity_at_that_load():
    """Each sample's capacity must be the tyre model's own peak at that sample's loads.

    This is the assertion that fails on the old code for both axes: the constants 16.0 and
    ay_limit are numbers no load, camber or tyre temperature produces.
    """
    params = DynamicVehicleParams()
    sim = DynamicLapSimulator(params, dt_fixed_s=0.001)
    res = solve_dynamic_lap(sim, _circuit(), initial_speed_mps=20.0, max_simulation_time_s=3.0)

    loads = np.asarray(res.wheel_loads_n)
    temps = [
        np.asarray(res.tire_temp_fl),
        np.asarray(res.tire_temp_fr),
        np.asarray(res.tire_temp_rl),
        np.asarray(res.tire_temp_rr),
    ]
    ax = np.asarray(res.ax_available)
    ay = np.asarray(res.ay_available)
    n = ax.size
    assert n > 10 and loads.shape == (4, n)

    idx = np.unique(np.linspace(0, n - 1, 11).astype(int))
    for i in idx:
        caps = [
            _tyre_peak_forces(
                float(loads[k, i]), 0.0, params.tire_coeffs,
                params.nominal_tire_pressure_bar, float(temps[k][i]),
            )
            for k in range(4)
        ]
        expect_x = sum(c[0] for c in caps) / params.mass_kg
        expect_y = sum(c[1] for c in caps) / params.mass_kg
        assert ax[i] == pytest.approx(expect_x, rel=0.02), f"sample {i} longitudinal"
        assert ay[i] == pytest.approx(expect_y, rel=0.02), f"sample {i} lateral"
