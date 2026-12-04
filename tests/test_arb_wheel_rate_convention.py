"""Independent checks that a single-wheel anti-roll bar rate [N/m] gives K_phi = 0.5 * k * track^2.

Both inputs are documented as rates at the wheel in N/m:
  * physics/suspension_aero_coupling.SuspensionConfig.k_arb_front / k_arb_rear
  * physics/dynamic_lap_sim.DynamicVehicleParams.k_arb_front_nm / k_arb_rear_nm

Derivation, written before running anything. A roll angle phi moves the left wheel up and the
right wheel down by (track / 2) * phi.  A bar with rate k at the wheel pushes each wheel with
k * (track / 2) * phi, and the two forces act at +-(track / 2) from the roll axis, so

    M_bar = 2 * k * (track / 2) * phi * (track / 2) = 0.5 * k * track^2 * phi.

So K_phi,bar = 0.5 * k * track^2 [N*m/rad].  Every reference number below is hand arithmetic from
that line; none is read from a solver run.
"""
import dataclasses

import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DriverControls,
    DynamicLapSimulator,
    DynamicVehicleParams,
    DynamicVehicleState,
)
from suspensionlab.physics.suspension_aero_coupling import SuspensionConfig


def test_suspension_config_arb_roll_stiffness_is_half_k_track_squared():
    # Bar only: spring rate is set so its term is tiny relative to the bar's, then subtracted
    # exactly using the spring term of the same formula (0.5 * k_s * MR^2 * track^2).
    cfg = SuspensionConfig(k_spring_front=35_000.0, k_arb_front=15_000.0, motion_ratio_front=0.85,
                           k_spring_rear=45_000.0, k_arb_rear=10_000.0, motion_ratio_rear=0.90)
    # front, track 1.60: spring 0.5 * 35000 * 0.85^2 * 1.6^2 = 32368.0 ; bar 0.5 * 15000 * 2.56 = 19200.0
    assert cfg.roll_stiffness_front(1.60) == pytest.approx(32_368.0 + 19_200.0, rel=1e-9)
    # rear, track 1.55: spring 0.5 * 45000 * 0.9^2 * 1.55^2 = 43785.5625 ; bar 0.5 * 10000 * 2.4025 = 12012.5
    assert cfg.roll_stiffness_rear(1.55) == pytest.approx(43_785.5625 + 12_012.5, rel=1e-9)


def test_suspension_config_arb_term_alone_is_wheel_rate_formula():
    # Same config with the bar removed: the difference is the bar's roll stiffness alone.
    with_bar = SuspensionConfig(k_arb_front=20_000.0)
    no_bar = SuspensionConfig(k_arb_front=0.0)
    bar_only = with_bar.roll_stiffness_front(1.60) - no_bar.roll_stiffness_front(1.60)
    assert bar_only == pytest.approx(0.5 * 20_000.0 * 1.60 ** 2, rel=1e-9)  # 25600.0 N*m/rad


def _roll_accel(k_arb_front_nm, phi):
    p = dataclasses.replace(DynamicVehicleParams(), k_arb_front_nm=k_arb_front_nm, k_arb_rear_nm=0.0)
    sim = DynamicLapSimulator(p, dt_fixed_s=0.001)
    st = DynamicVehicleState(u_mps=15.0, roll_phi=phi)
    ctrl = DriverControls(throttle=0.0, brake=0.0, steering_deg=0.0, gear=3)
    return p, sim.compute_derivatives(st, ctrl)["d_roll_rate"]


def test_dynamic_solver_bar_moment_is_half_k_track_squared_times_roll():
    # Only the front bar rate differs between the two evaluations at an identical state, so the
    # change in roll acceleration times I_x is the bar's moment on the sprung mass alone.
    # Expected: -0.5 * k * tw_f^2 * phi = -0.5 * 25000 * 1.60^2 * 0.01 = -320.0 N*m.
    phi = 0.01
    p, a0 = _roll_accel(0.0, phi)
    _, a1 = _roll_accel(25_000.0, phi)
    assert p.tw_f_m == pytest.approx(1.60)
    assert (a1 - a0) * p.I_x == pytest.approx(-320.0, rel=1e-6)


def test_sensitivity_to_arb_perturbed_balance_uses_wheel_rate_bar():
    """Hand derivation, class defaults, tracks 1.60/1.55, bar +5000 N/m at the front.

    front perturbed = 0.5*35000*0.85^2*1.60^2 + 0.5*20000*1.60^2 = 32368 + 25600 = 57968
    rear baseline   = 43785.5625 + 12012.5                        = 55798.0625
    balance         = 57968 / (57968 + 55798.0625)                = 0.50954 -> 0.5095
    baseline        = 51568 / (51568 + 55798.0625)                = 0.48030 -> 0.4803
    """
    from suspensionlab.physics.lap_sim import MassProperties, AeroMap
    from suspensionlab.physics.suspension_aero_coupling import CoupledVehicleModel, SuspensionConfig

    model = CoupledVehicleModel(mass_props=MassProperties(), aero=AeroMap(), suspension=SuspensionConfig())
    out = model.sensitivity_to_arb(v=50.0, ay=2.0 * 9.81, delta_arb_front=5_000.0)
    assert out["baseline_arb_balance"] == pytest.approx(0.4803, abs=5e-5)
    assert out["perturbed_arb_balance"] == pytest.approx(0.5095, abs=5e-5)
