"""Conservation budget proofs: closed-form damper work, closure, and a broken trace that must fail."""

import math

import numpy as np
import pytest

from suspensionlab.apexsim.conservation import (
    ConservationEngine,
    CornerTrace,
    TOLERANCE_TIME_DOMAIN,
    TraceSamples,
)


def _trace(time, speed, spring, damper_force, damper_velocity, mass=300.0):
    n = time.size
    zeros = np.zeros(n)
    return TraceSamples(
        time_s=time,
        speed_ms=speed,
        height_m=np.zeros(n),
        mass_kg=mass,
        corners={
            "FL": CornerTrace(
                spring_deflection_m=spring,
                spring_rate_n_per_m=30000.0,
                damper_force_n=damper_force,
                damper_velocity_m_per_s=damper_velocity,
            )
        },
        tire_slip_power_w=zeros,
        aero_drag_force_n=zeros,
        drive_force_n=zeros,
        brake_force_n=zeros,
    )


def test_undamped_oscillator_closes_the_budget():
    mass, k, periods = 300.0, 30000.0, 3
    omega = math.sqrt(k / mass)
    time = np.linspace(0.0, periods * 2 * math.pi / omega, 20001)
    x = 0.01 * np.cos(omega * time)
    v = -0.01 * omega * np.sin(omega * time)
    zeros = np.zeros_like(time)
    budget = ConservationEngine().evaluate(_trace(time, v, x, zeros, zeros, mass=mass))
    assert budget.verdict == "CONSERVED"
    assert budget.epsilon < 1e-6


def test_damper_work_matches_the_closed_form_integral():
    c = 2500.0
    v0, omega = 0.4, 20.0
    periods = 2
    time = np.linspace(0.0, periods * 2 * math.pi / omega, 20001)
    v = v0 * np.sin(omega * time)
    force = -c * v
    budget = ConservationEngine().evaluate(_trace(time, v, np.zeros_like(time), force, v))
    expected = -c * v0 ** 2 * (periods * 2 * math.pi / omega) / 2.0
    assert budget.damper_work_j == pytest.approx(expected, rel=1e-4)
    assert budget.damper_work_bump_j + budget.damper_work_rebound_j == pytest.approx(
        budget.damper_work_j, rel=1e-9
    )


def test_damped_oscillator_closes_inside_the_time_domain_tolerance():
    mass, k, c = 300.0, 30000.0, 1800.0
    omega = math.sqrt(k / mass)
    zeta = c / (2 * math.sqrt(k * mass))
    omega_d = omega * math.sqrt(1 - zeta ** 2)
    time = np.linspace(0.0, 1.0, 40001)
    x = 0.01 * np.exp(-zeta * omega * time) * np.cos(omega_d * time)
    v = np.gradient(x, time)
    force = -c * v
    budget = ConservationEngine().evaluate(_trace(time, v, x, force, v, mass=mass))
    assert budget.verdict == "CONSERVED"
    assert budget.epsilon < TOLERANCE_TIME_DOMAIN


def test_a_broken_trace_is_declared_unconserved():
    mass, k, c = 300.0, 30000.0, 1800.0
    omega = math.sqrt(k / mass)
    zeta = c / (2 * math.sqrt(k * mass))
    omega_d = omega * math.sqrt(1 - zeta ** 2)
    time = np.linspace(0.0, 1.0, 20001)
    x = 0.01 * np.exp(-zeta * omega * time) * np.cos(omega_d * time)
    v = np.gradient(x, time)
    broken_force = -1.5 * c * v  # 50 % too much damping: the books cannot balance
    budget = ConservationEngine().evaluate(_trace(time, v, x, broken_force, v, mass=mass))
    assert budget.verdict == "UNCONSERVED"
    assert budget.epsilon > TOLERANCE_TIME_DOMAIN


def test_trace_validation_rejects_bad_input():
    time = np.array([0.0, 2.0, 1.0])
    bad = _trace(time, np.array([1.0, 1.0, 1.0]), np.zeros(3), np.zeros(3), np.zeros(3))
    with pytest.raises(Exception):
        bad.validate()


def test_pulse_check_converts_the_authored_spring_rate_to_the_wheel():
    """One authored spring rate must mean one thing: the seat rate the lap engine converts.

    The pulse check used to feed the authored rate straight into the heave model as if it acted
    at the wheel, so the conservation audit ran a car roughly three times stiffer than the one
    the lap engine solved. It must convert by the motion ratio squared, the way the lap engine
    and the bumpstop and damper rates already do.
    """
    from suspensionlab.apexsim.conservation import run_vehicle_damper_pulse_check
    from suspensionlab.apexsim.presets import fsae_preset
    from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics

    rack = reference_front_kinematics()
    manifest = fsae_preset()
    out = run_vehicle_damper_pulse_check(manifest, rack=rack)

    mr_f = rack.pose(0.0, 0.0, "right").motion_ratio
    mr_r = rack.pose(0.0, 0.0, "right").motion_ratio
    seat_f = float(manifest.value("spring_rate_front_n_per_m"))
    seat_r = float(manifest.value("spring_rate_rear_n_per_m"))

    expected_f = seat_f * mr_f * mr_f
    expected_r = seat_r * mr_r * mr_r

    assert out["motion_ratio"] == pytest.approx({"front": mr_f, "rear": mr_r})
    assert out["spring_rate_n_per_m"]["FL"] == pytest.approx(expected_f), (
        f"the audit ran a front spring of {out['spring_rate_n_per_m']['FL']:.1f} N/m; the authored "
        f"seat rate {seat_f:.1f} N/m at motion ratio {mr_f:.10f} is a wheel rate of {expected_f:.1f} N/m"
    )
    assert out["spring_rate_n_per_m"]["RR"] == pytest.approx(expected_r)
    # the conversion has to bite: the wheel rate is materially below the authored seat rate
    assert out["spring_rate_n_per_m"]["FL"] < 0.5 * seat_f

    # and the heave mode the audit actually integrated is the converted one, not the unconverted one
    k_total = 2.0 * out["spring_rate_n_per_m"]["FL"] + 2.0 * out["spring_rate_n_per_m"]["RL"]
    wn = math.sqrt(k_total / out["sprung_mass_kg"])
    expected_wn = math.sqrt((2.0 * expected_f + 2.0 * expected_r) / out["sprung_mass_kg"])
    assert wn == pytest.approx(expected_wn, rel=1e-12), (
        f"the audit integrated a heave mode at {wn:.4f} rad/s; converting the seat rates puts it at "
        f"{expected_wn:.4f} rad/s, and leaving them unconverted puts it at "
        f"{math.sqrt((2.0 * seat_f + 2.0 * seat_r) / out['sprung_mass_kg']):.4f} rad/s"
    )

    # the audit still closes on the converted trace
    assert out["verdict"] == "CONSERVED"
    assert out["epsilon"] < TOLERANCE_TIME_DOMAIN
