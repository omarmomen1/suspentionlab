"""The quarter-car truth model the Fingerprint calibration harness is built on.

This is deliberately a *small* model. It exists so the harness has a plant whose
parameters are known exactly, not so it can simulate a car. Anything the harness
learns about a method here is a statement about the method under this plant; see
``studies.HARNESS_LIMITS`` for what that leaves out.

Conventions, fixed once for the whole harness:

* state ``x = [z_s, z_s_dot, z_u, z_u_dot]`` in perturbation coordinates, so the
  static equilibrium is ``x = 0`` and the road input is the road *height above
  the flat reference*, not an absolute height;
* ``x_susp = z_s - z_u`` is suspension travel, positive in rebound (body moving
  away from the wheel);
* stiffness and damping are quoted **at the wheel** (``k_w``, ``c_w``). A spring
  rate at the spring seat and a motion ratio only ever enter as ``k_w = k_s *
  MR**2``, which is why a vertical test cannot separate them. That is a
  structural fact of this model, asserted in the tests, not an implementation
  choice.

Linear plant::

    m_s z_s_ddot = -k_w (z_s - z_u) - c_w (z_s_dot - z_u_dot)
    m_u z_u_ddot =  k_w (z_s - z_u) + c_w (z_s_dot - z_u_dot)
                    + k_t (z_r - z_u) + c_t (z_r_dot - z_u_dot)

The nonlinear variants in ``TruthModel`` exist only to *generate* data for the
falsification study: the reference identifier always fits the linear plant, so
a misspecified generator is a model error the identifier cannot represent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy.linalg import eigvals
from scipy.signal import cont2discrete, lfilter, ss2tf

G = 9.80665

#: Output channels, in the order every array in this harness uses them.
CHANNELS = ("a_s", "a_u", "x_susp")

#: Physical parameter order for the reference identifier.
PARAMETERS = ("m_s", "m_u", "k_w", "c_w", "k_t")

UNITS = {
    "m_s": "kg",
    "m_u": "kg",
    "k_w": "N/m",
    "c_w": "N.s/m",
    "k_t": "N/m",
}


@dataclass(frozen=True)
class QuarterCarTruth:
    """A known quarter car. Every field is the value the harness treats as truth."""

    m_s: float = 340.0        # sprung mass at the corner [kg]
    m_u: float = 42.0         # unsprung mass [kg]
    k_w: float = 26_000.0     # wheel rate [N/m]
    c_w: float = 2_200.0      # wheel damping rate [N.s/m]
    k_t: float = 260_000.0    # tyre vertical stiffness [N/m]
    c_t: float = 0.0          # tyre vertical damping [N.s/m]

    def as_array(self) -> np.ndarray:
        return np.array([self.m_s, self.m_u, self.k_w, self.c_w, self.k_t], dtype=float)

    def state_space(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Continuous A, B, C, D for the linear plant.

        Two inputs (road height and road rate, because tyre damping couples to
        the rate) and four outputs: the three measured channels plus wheel
        height, which the harness uses for its own checks.
        """
        ms, mu, kw, cw, kt, ct = (
            self.m_s, self.m_u, self.k_w, self.c_w, self.k_t, self.c_t
        )
        A = np.array(
            [
                [0.0, 1.0, 0.0, 0.0],
                [-kw / ms, -cw / ms, kw / ms, cw / ms],
                [0.0, 0.0, 0.0, 1.0],
                [kw / mu, cw / mu, -(kw + kt) / mu, -(cw + ct) / mu],
            ]
        )
        B = np.array([[0.0, 0.0], [0.0, 0.0], [0.0, 0.0], [kt / mu, ct / mu]])
        C = np.array([A[1], A[3], [1.0, 0.0, -1.0, 0.0], [0.0, 0.0, 1.0, 0.0]])
        D = np.array([[0.0, 0.0], [B[3, 0], B[3, 1]], [0.0, 0.0], [0.0, 0.0]])
        return A, B, C, D

    def modal_properties(self) -> dict:
        """Eigenvalue-based ride and wheel-hop modes, for the harness's own checks."""
        A, _, _, _ = self.state_space()
        lam = eigvals(A)
        poles = sorted(
            [complex(z) for z in lam if abs(z.imag) > 1e-9], key=lambda z: abs(z.imag)
        )
        out = {}
        if len(poles) < 4:
            # Overdamped: no conjugate pair, so no damping ratio exists to report.
            out["f_ride_hz"] = float(np.sqrt(self.k_w / self.m_s) / (2 * np.pi))
            out["f_wheel_hz"] = float(
                np.sqrt((self.k_w + self.k_t) / self.m_u) / (2 * np.pi)
            )
            out["zeta_ride"] = None
            out["zeta_wheel"] = None
            return out
        ride, wheel = poles[0], poles[2]
        out["f_ride_hz"] = float(abs(ride) / (2 * np.pi))
        out["zeta_ride"] = float(-ride.real / abs(ride))
        out["f_wheel_hz"] = float(abs(wheel) / (2 * np.pi))
        out["zeta_wheel"] = float(-wheel.real / abs(wheel))
        return out

    def static_corner_load_n(self) -> float:
        return (self.m_s + self.m_u) * G

    def static_tyre_deflection_mm(self) -> float:
        return 1000.0 * self.static_corner_load_n() / self.k_t


@dataclass(frozen=True)
class TruthModel:
    """A truth the harness can generate from, linear or deliberately misspecified.

    ``damper``: ``"linear"`` or ``"digressive"`` (compression/rebound asymmetry
    with a saturating knee, as a real bleed-valve damper does).
    ``bump_stop_rate``: progressive stiffness [N/m/m^2] engaging beyond
    ``bump_stop_gap_m`` of travel in either direction; 0 disables.
    ``tyre_liftoff``: clamp the tyre force at zero load, as a wheel leaving the
    road does.
    """

    car: QuarterCarTruth = field(default_factory=QuarterCarTruth)
    damper: str = "linear"
    damper_knee_m_s: float = 0.25
    damper_rebound_factor: float = 1.4
    damper_compression_factor: float = 0.7
    damper_post_knee_fraction: float = 0.25
    bump_stop_rate: float = 0.0
    bump_stop_gap_m: float = 0.060
    tyre_liftoff: bool = False

    @property
    def is_linear(self) -> bool:
        return (
            self.damper == "linear"
            and self.bump_stop_rate == 0.0
            and not self.tyre_liftoff
        )

    def extra_spring_force(self, x_susp: float) -> float:
        """Force from the bump stops [N], positive pushing the body up."""
        if self.bump_stop_rate <= 0.0:
            return 0.0
        # x_susp > 0 is rebound (body away from wheel); compression is negative.
        if x_susp < -self.bump_stop_gap_m:
            # Compression: the stop pushes the body up.
            d = -x_susp - self.bump_stop_gap_m
            return self.bump_stop_rate * d * d
        if x_susp > self.bump_stop_gap_m:
            # Rebound: the droop stop pulls the body down.
            d = x_susp - self.bump_stop_gap_m
            return -self.bump_stop_rate * d * d
        return 0.0

    def damper_force(self, v_susp: float) -> float:
        """Damper force [N] on the sprung mass, positive upwards."""
        c = self.car.c_w
        if self.damper == "linear":
            return -c * v_susp
        # v_susp > 0 is rebound.
        scale = self.damper_rebound_factor if v_susp > 0 else self.damper_compression_factor
        speed = abs(v_susp)
        knee = self.damper_knee_m_s
        if speed <= knee:
            force = c * scale * speed
        else:
            force = c * scale * (knee + self.damper_post_knee_fraction * (speed - knee))
        return -np.sign(v_susp) * force

    def derivatives(self, x: np.ndarray, z_r: float, dz_r: float) -> np.ndarray:
        z_s, dz_s, z_u, dz_u = x
        car = self.car
        x_susp = z_s - z_u
        v_susp = dz_s - dz_u
        # Force on the sprung mass from the suspension, positive upwards.
        f_susp = -car.k_w * x_susp + self.damper_force(v_susp) + self.extra_spring_force(x_susp)
        f_tire = car.k_t * (z_r - z_u) + car.c_t * (dz_r - dz_u)
        if self.tyre_liftoff:
            static = car.static_corner_load_n()
            if static + f_tire < 0.0:
                f_tire = -static
        ddz_s = f_susp / car.m_s
        ddz_u = (-f_susp + f_tire) / car.m_u
        return np.array([dz_s, ddz_s, dz_u, ddz_u])


def simulate_linear(
    car: QuarterCarTruth, z_r: np.ndarray, dz_r: np.ndarray, fs: float
) -> dict[str, np.ndarray]:
    """Exact zero-order-hold response of the linear plant to a sampled road input.

    The input is held between samples, which is the standard reading of a logged
    channel. At 500 Hz against a 13 Hz wheel-hop mode the discretisation error is
    far below the sensor noise the harness models.
    """
    A, B, C, D = car.state_space()
    Ad, Bd, Cd, Dd, _ = cont2discrete((A, B, C, D), 1.0 / fs, method="zoh")
    Ad, Bd, Cd, Dd = map(np.asarray, (Ad, Bd, Cd, Dd))
    u = np.vstack([z_r, dz_r])
    y = np.zeros((4, z_r.size))
    for j in range(2):
        num, den = ss2tf(Ad, Bd, Cd, Dd, input=j)
        for i in range(4):
            y[i] += lfilter(num[i], den, u[j])
    return {
        "a_s": y[0],
        "a_u": y[1],
        "x_susp": y[2],
        "z_u": y[3],
    }


def simulate(
    model: TruthModel, z_r: np.ndarray, dz_r: np.ndarray, fs: float
) -> dict[str, np.ndarray]:
    """Generate the three measured channels plus wheel height.

    Linear plants take the exact discrete path; a misspecified plant is
    integrated with fixed-step RK4 on the same sample grid.
    """
    if model.is_linear:
        return simulate_linear(model.car, z_r, dz_r, fs)

    dt = 1.0 / fs
    n = z_r.size
    out = {k: np.zeros(n) for k in ("a_s", "a_u", "x_susp", "z_u")}
    x = np.zeros(4)
    for k in range(n):
        def f(state: np.ndarray) -> np.ndarray:
            return model.derivatives(state, z_r[k], dz_r[k])

        k1 = f(x)
        k2 = f(x + 0.5 * dt * k1)
        k3 = f(x + 0.5 * dt * k2)
        k4 = f(x + dt * k3)
        x = x + (dt / 6.0) * (k1 + 2 * k2 + 2 * k3 + k4)
        out["a_s"][k] = k1[1]
        out["a_u"][k] = k1[3]
        out["x_susp"][k] = x[0] - x[2]
        out["z_u"][k] = x[2]
    return out


def channel_prediction(
    theta: np.ndarray, z_r: np.ndarray, dz_r: np.ndarray, fs: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Predict the three measured channels for a parameter vector, linearly."""
    car = QuarterCarTruth(
        m_s=float(theta[0]),
        m_u=float(theta[1]),
        k_w=float(theta[2]),
        c_w=float(theta[3]),
        k_t=float(theta[4]),
    )
    y = simulate_linear(car, z_r, dz_r, fs)
    return y["a_s"], y["a_u"], y["x_susp"]


def response_spectrum(
    car: QuarterCarTruth, frequencies_hz: np.ndarray
) -> dict[str, np.ndarray]:
    """Complex road-to-channel transfer functions, used by the identifiability tests.

    Body acceleration and wheel acceleration per unit road displacement. These
    are what a frequency-domain identifier would fit, and they make the scale
    invariance visible without any simulation.
    """
    A, B, C, D = car.state_space()
    s = 2j * np.pi * frequencies_hz
    n = s.size
    H = np.zeros((4, n), dtype=complex)
    eye = np.eye(4)
    for k, sk in enumerate(s):
        H[:, k] = (C @ np.linalg.solve(sk * eye - A, B[:, 0])).ravel()
    return {"a_s": H[0], "a_u": H[1], "x_susp": H[2], "z_u": H[3]}


__all__ = [
    "CHANNELS",
    "PARAMETERS",
    "UNITS",
    "G",
    "QuarterCarTruth",
    "TruthModel",
    "simulate",
    "simulate_linear",
    "channel_prediction",
    "response_spectrum",
]
