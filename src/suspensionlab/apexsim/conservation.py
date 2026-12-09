"""ApexSim 2.0 conservation budget engine.

First-principles work and energy accounting over any time-domain trace.

The budget is written on the sprung mass. For a trace from ``t0`` to ``t1``:

    dEk + dEp + dEs = W_damper + W_drivetrain + W_brake + W_aero + W_tire

* ``dEk = 0.5 m (v1^2 - v0^2)`` kinetic energy change
* ``dEp = m g (h1 - h0)`` gravitational potential change
* ``dEs = sum_corners 0.5 k (x1^2 - x0^2)`` elastic energy change in the springs
* ``W_damper = integral F_d v_d dt`` work done by the dampers on the body
  (negative in a normal damper: it removes energy). Split into bump and rebound.
* ``W_drivetrain = integral F_drive v dt``
* ``W_brake = -integral F_brake v dt``
* ``W_aero = -integral F_drag v dt``
* ``W_tire = -integral P_slip dt`` with ``P_slip`` the positive slip power
  dissipated in the contact patch

Sign convention: ``damper_force_n`` is the force the damper applies to the
sprung mass in +z and ``damper_velocity_m_per_s`` is the sprung mass velocity
relative to the unsprung mass in +z. A damper therefore contributes
``F * v <= 0``.

The residual is normalised by the largest energy scale in the trace, so
``epsilon`` is dimensionless and comparable between runs:

    epsilon = |lhs - rhs| / max(1 J, |dEk| + |dEp| + |dEs| + sum |W|)

Verdict: ``CONSERVED`` when ``epsilon <= tolerance``, otherwise ``UNCONSERVED``.
Default tolerances are the ones the spec fixes: 1e-3 relative for a
quasi-steady lap trace and 1e-4 for a time-domain damper work loop.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, Optional, Sequence

import numpy as np

from suspensionlab.apexsim.spring_axis import at_the_wheel

if TYPE_CHECKING:
    from suspensionlab.apexsim.truth_registry import VehicleTruthManifest

GRAVITY = 9.80665

TOLERANCE_QUASI_STEADY = 1e-3
TOLERANCE_TIME_DOMAIN = 1e-4


class ConservationError(ValueError):
    """The trace is malformed or inconsistent."""


@dataclass(frozen=True)
class CornerTrace:
    """Damper and spring state for one corner over the trace."""

    spring_deflection_m: np.ndarray
    spring_rate_n_per_m: float
    damper_force_n: np.ndarray
    damper_velocity_m_per_s: np.ndarray

    def validate(self, n: int, corner: str) -> None:
        for name in ("spring_deflection_m", "damper_force_n", "damper_velocity_m_per_s"):
            arr = np.asarray(getattr(self, name), dtype=float)
            if arr.shape != (n,):
                raise ConservationError(f"{corner}.{name} has {arr.size} samples, expected {n}")
            if not np.all(np.isfinite(arr)):
                raise ConservationError(f"{corner}.{name} contains a non-finite value")
        if not math.isfinite(self.spring_rate_n_per_m) or self.spring_rate_n_per_m < 0.0:
            raise ConservationError(f"{corner}.spring_rate_n_per_m must be finite and non-negative")


@dataclass(frozen=True)
class TraceSamples:
    """One simulation trace, as arrays sampled at the same instants."""

    time_s: np.ndarray
    speed_ms: np.ndarray
    height_m: np.ndarray
    mass_kg: float
    corners: Dict[str, CornerTrace]
    tire_slip_power_w: np.ndarray
    aero_drag_force_n: np.ndarray
    drive_force_n: np.ndarray
    brake_force_n: np.ndarray

    def validate(self) -> int:
        time = np.asarray(self.time_s, dtype=float)
        if time.ndim != 1 or time.size < 3:
            raise ConservationError("a trace needs at least three samples")
        if not np.all(np.isfinite(time)):
            raise ConservationError("time contains a non-finite value")
        if not np.all(np.diff(time) > 0.0):
            raise ConservationError("time must be strictly increasing")
        n = time.size
        for name in (
            "speed_ms",
            "height_m",
            "tire_slip_power_w",
            "aero_drag_force_n",
            "drive_force_n",
            "brake_force_n",
        ):
            arr = np.asarray(getattr(self, name), dtype=float)
            if arr.shape != (n,):
                raise ConservationError(f"{name} has {arr.size} samples, expected {n}")
            if not np.all(np.isfinite(arr)):
                raise ConservationError(f"{name} contains a non-finite value")
        if not math.isfinite(self.mass_kg) or self.mass_kg <= 0.0:
            raise ConservationError("mass_kg must be finite and positive")
        if not self.corners:
            raise ConservationError("a trace needs at least one corner")
        for corner, trace in self.corners.items():
            trace.validate(n, corner)
        return n


@dataclass(frozen=True)
class ConservationBudget:
    """The audit result. Every number here is an integral of the trace."""

    regime: str
    tolerance: float
    delta_kinetic_j: float
    delta_potential_j: float
    delta_spring_j: float
    damper_work_j: float
    damper_work_bump_j: float
    damper_work_rebound_j: float
    drivetrain_work_j: float
    brake_work_j: float
    aero_work_j: float
    tire_work_j: float
    residual_j: float
    epsilon: float
    verdict: str
    per_corner: Dict[str, Dict[str, float]]
    hysteresis: Dict[str, Dict[str, list]]

    def to_dict(self) -> dict:
        return {
            "regime": self.regime,
            "tolerance": self.tolerance,
            "delta_kinetic_j": self.delta_kinetic_j,
            "delta_potential_j": self.delta_potential_j,
            "delta_spring_j": self.delta_spring_j,
            "damper_work_j": self.damper_work_j,
            "damper_work_bump_j": self.damper_work_bump_j,
            "damper_work_rebound_j": self.damper_work_rebound_j,
            "drivetrain_work_j": self.drivetrain_work_j,
            "brake_work_j": self.brake_work_j,
            "aero_work_j": self.aero_work_j,
            "tire_work_j": self.tire_work_j,
            "residual_j": self.residual_j,
            "epsilon": self.epsilon,
            "verdict": self.verdict,
            "per_corner": self.per_corner,
            "hysteresis": self.hysteresis,
        }


def _trapz(values: np.ndarray, time: np.ndarray) -> float:
    """Trapezoidal integral. Explicit, so numpy's API renames cannot change it."""
    values = np.asarray(values, dtype=float)
    time = np.asarray(time, dtype=float)
    return float(np.sum(0.5 * (values[1:] + values[:-1]) * np.diff(time)))


class ConservationEngine:
    """Evaluates the energy budget of a trace."""

    def __init__(self, gravity: float = GRAVITY) -> None:
        self.gravity = float(gravity)

    def evaluate(
        self,
        trace: TraceSamples,
        *,
        regime: str = "time_domain",
        tolerance: Optional[float] = None,
    ) -> ConservationBudget:
        n = trace.validate()
        if tolerance is None:
            if regime == "quasi_steady":
                tolerance = TOLERANCE_QUASI_STEADY
            elif regime == "time_domain":
                tolerance = TOLERANCE_TIME_DOMAIN
            else:
                raise ConservationError(
                    f"unknown regime '{regime}'; use 'quasi_steady' or 'time_domain'"
                )
        if not math.isfinite(tolerance) or tolerance <= 0.0:
            raise ConservationError("tolerance must be finite and positive")

        time = np.asarray(trace.time_s, dtype=float)
        speed = np.asarray(trace.speed_ms, dtype=float)
        height = np.asarray(trace.height_m, dtype=float)
        mass = float(trace.mass_kg)

        delta_kinetic = 0.5 * mass * (speed[-1] ** 2 - speed[0] ** 2)
        delta_potential = mass * self.gravity * (height[-1] - height[0])

        delta_spring = 0.0
        damper_work = 0.0
        damper_bump = 0.0
        damper_rebound = 0.0
        per_corner: Dict[str, Dict[str, float]] = {}
        hysteresis: Dict[str, Dict[str, list]] = {}

        for corner, ct in trace.corners.items():
            deflection = np.asarray(ct.spring_deflection_m, dtype=float)
            force = np.asarray(ct.damper_force_n, dtype=float)
            velocity = np.asarray(ct.damper_velocity_m_per_s, dtype=float)

            corner_spring = 0.5 * ct.spring_rate_n_per_m * (deflection[-1] ** 2 - deflection[0] ** 2)
            power = force * velocity
            corner_damper = _trapz(power, time)
            bump_mask = velocity > 0.0
            rebound_mask = velocity < 0.0
            corner_bump = _trapz(np.where(bump_mask, power, 0.0), time)
            corner_rebound = _trapz(np.where(rebound_mask, power, 0.0), time)

            delta_spring += corner_spring
            damper_work += corner_damper
            damper_bump += corner_bump
            damper_rebound += corner_rebound

            per_corner[corner] = {
                "spring_energy_change_j": float(corner_spring),
                "damper_work_j": float(corner_damper),
                "damper_work_bump_j": float(corner_bump),
                "damper_work_rebound_j": float(corner_rebound),
                "peak_damper_force_n": float(np.max(np.abs(force))),
                "peak_damper_velocity_m_per_s": float(np.max(np.abs(velocity))),
            }
            hysteresis[corner] = {
                "velocity_m_per_s": velocity.tolist(),
                "force_n": force.tolist(),
            }

        drivetrain_work = _trapz(np.asarray(trace.drive_force_n, dtype=float) * speed, time)
        brake_work = -_trapz(np.asarray(trace.brake_force_n, dtype=float) * speed, time)
        aero_work = -_trapz(np.asarray(trace.aero_drag_force_n, dtype=float) * speed, time)
        tire_work = -_trapz(np.asarray(trace.tire_slip_power_w, dtype=float), time)

        lhs = delta_kinetic + delta_potential + delta_spring
        rhs = damper_work + drivetrain_work + brake_work + aero_work + tire_work
        residual = abs(lhs - rhs)
        scale = max(
            1.0,
            abs(delta_kinetic)
            + abs(delta_potential)
            + abs(delta_spring)
            + abs(damper_work)
            + abs(drivetrain_work)
            + abs(brake_work)
            + abs(aero_work)
            + abs(tire_work),
        )
        epsilon = residual / scale
        verdict = "CONSERVED" if epsilon <= tolerance else "UNCONSERVED"

        return ConservationBudget(
            regime=regime,
            tolerance=float(tolerance),
            delta_kinetic_j=float(delta_kinetic),
            delta_potential_j=float(delta_potential),
            delta_spring_j=float(delta_spring),
            damper_work_j=float(damper_work),
            damper_work_bump_j=float(damper_bump),
            damper_work_rebound_j=float(damper_rebound),
            drivetrain_work_j=float(drivetrain_work),
            brake_work_j=float(brake_work),
            aero_work_j=float(aero_work),
            tire_work_j=float(tire_work),
            residual_j=float(residual),
            epsilon=float(epsilon),
            verdict=verdict,
            per_corner=per_corner,
            hysteresis=hysteresis,
        )


def run_vehicle_damper_pulse_check(
    manifest: "VehicleTruthManifest",
    *,
    motion_ratio_front: Optional[float] = None,
    motion_ratio_rear: Optional[float] = None,
    initial_velocity_ms: float = 0.25,
    duration_s: float = 0.8,
    steps: int = 4000,
) -> dict:
    """Run ConservationEngine on a deterministic heave/damper impulse trace.

    Parameterizes a pure-heave sprung-mass impulse using the active vehicle's
    corner mass distribution, front/rear spring rates, and asymmetric
    bump/rebound damper coefficients, then audits the resulting time-domain
    trace with :class:`ConservationEngine`.

    The trace is a wheel-displacement trace, so the stiffness and damping in it
    must be rates at the wheel. The manifest authors them at the spring seat, and
    the two motion ratios are what convert them. They are required rather than
    defaulted: a missing ratio is a caller that has not said which axis the car is
    on, and guessing one would put this check on a different axis from the lap
    engine, which is the disagreement this parameter exists to close.
    """
    if motion_ratio_front is None or motion_ratio_rear is None:
        raise ValueError(
            "run_vehicle_damper_pulse_check needs motion_ratio_front and "
            "motion_ratio_rear: the manifest's spring and damper rates are authored at "
            "the spring seat and this check runs on wheel displacement, so it converts "
            "with the motion ratio squared the same way the lap engine does. Pass the "
            "engine's static_motion_ratios()."
        )
    mass_total = float(manifest.value("mass_kg"))
    unsprung = float(manifest.value("unsprung_mass_kg"))
    sprung_mass = max(1.0, mass_total - unsprung)
    weight_front = float(manifest.value("weight_dist_front"))
    corner_masses = {
        "FL": 0.5 * weight_front * sprung_mass,
        "FR": 0.5 * weight_front * sprung_mass,
        "RL": 0.5 * (1.0 - weight_front) * sprung_mass,
        "RR": 0.5 * (1.0 - weight_front) * sprung_mass,
    }
    k_f = at_the_wheel(float(manifest.value("spring_rate_front_n_per_m")), motion_ratio_front)
    k_r = at_the_wheel(float(manifest.value("spring_rate_rear_n_per_m")), motion_ratio_rear)
    c_bf = at_the_wheel(float(manifest.value("damper_bump_front_n_s_per_m")), motion_ratio_front)
    c_rf = at_the_wheel(float(manifest.value("damper_rebound_front_n_s_per_m")), motion_ratio_front)
    c_br = at_the_wheel(float(manifest.value("damper_bump_rear_n_s_per_m")), motion_ratio_rear)
    c_rr = at_the_wheel(float(manifest.value("damper_rebound_rear_n_s_per_m")), motion_ratio_rear)

    k_total = 2.0 * k_f + 2.0 * k_r
    n = steps + 1
    dt = duration_s / steps
    time = np.linspace(0.0, duration_s, n)
    z = np.zeros(n, dtype=float)
    v = np.zeros(n, dtype=float)
    v[0] = float(initial_velocity_ms)

    def _accel(pos: float, vel: float) -> float:
        c_total = 2.0 * (c_bf + c_br) if vel >= 0.0 else 2.0 * (c_rf + c_rr)
        return -(k_total * pos + c_total * vel) / sprung_mass

    for i in range(steps):
        z0, v0 = z[i], v[i]
        k1_z, k1_v = v0, _accel(z0, v0)
        k2_z, k2_v = v0 + 0.5 * dt * k1_v, _accel(z0 + 0.5 * dt * k1_z, v0 + 0.5 * dt * k1_v)
        k3_z, k3_v = v0 + 0.5 * dt * k2_v, _accel(z0 + 0.5 * dt * k2_z, v0 + 0.5 * dt * k2_v)
        k4_z, k4_v = v0 + dt * k3_v, _accel(z0 + dt * k3_z, v0 + dt * k3_v)
        z[i + 1] = z0 + (dt / 6.0) * (k1_z + 2.0 * k2_z + 2.0 * k3_z + k4_z)
        v[i + 1] = v0 + (dt / 6.0) * (k1_v + 2.0 * k2_v + 2.0 * k3_v + k4_v)

    def _corner_force(vel: np.ndarray, c_bump: float, c_rebound: float) -> np.ndarray:
        return np.where(vel >= 0.0, -c_bump * vel, -c_rebound * vel)

    corners = {
        "FL": CornerTrace(z, k_f, _corner_force(v, c_bf, c_rf), v),
        "FR": CornerTrace(z, k_f, _corner_force(v, c_bf, c_rf), v),
        "RL": CornerTrace(z, k_r, _corner_force(v, c_br, c_rr), v),
        "RR": CornerTrace(z, k_r, _corner_force(v, c_br, c_rr), v),
    }
    zeros = np.zeros(n, dtype=float)
    trace = TraceSamples(
        time_s=time,
        speed_ms=v,
        height_m=zeros,
        mass_kg=sprung_mass,
        corners=corners,
        tire_slip_power_w=zeros,
        aero_drag_force_n=zeros,
        drive_force_n=zeros,
        brake_force_n=zeros,
    )
    budget = ConservationEngine().evaluate(trace, regime="time_domain")
    out = budget.to_dict()
    out["scope"] = "TIME_DOMAIN_DAMPER_PULSE_CHECK"
    out["sprung_mass_kg"] = sprung_mass
    out["corner_mass_kg"] = corner_masses
    return out
