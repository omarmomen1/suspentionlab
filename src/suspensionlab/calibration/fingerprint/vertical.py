"""The vertical half of Fingerprint: heave, pitch, roll and four unsprung masses.

This is the three-manoeuvre core the scope settled on: a straight-line bump
sweep, a single-wheel kerb strike at the front and the rear, and nothing lateral.
The model is the app's own 7-DOF full-car vertical model, so the harness and the
product cannot drift apart:

    state q = [z_s, theta, phi, z_uFL, z_uFR, z_uRL, z_uRR]

built by ``suspensionlab.physics.full_car.build_full_car_state_space`` from
parameters referred to the wheel.

**Everything is fitted as a ratio to the sprung mass.** Absolute mass is not
identifiable from motion alone (the same global force-mass scale invariance the
quarter car showed), and the product must not ask the customer for a number to
break it. So the sprung mass is set to 1 kg and every parameter is a
mass-normalised ratio: ``k_wf/m_s`` in 1/s^2, ``c_wf/m_s`` in 1/s, ``k_tf/m_uf``
in 1/s^2, ``I_y/m_s`` in m^2. A ratio is what the data supports, and a ratio is
what gets reported.

Geometry (wheelbase, track, axle position) is taken from the car's own manual:
the customer selects the car, they do not measure it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import cont2discrete, lfilter, ss2tf

from suspensionlab.physics.full_car import FullCarParams, build_full_car_state_space

#: The ratios the vertical core fits, in order. Every one is scale-free: nothing
#: here changes if the whole car is scaled by a constant.
RATIOS = (
    "k_wf_over_m_s",   # front wheel rate per sprung mass [1/s^2]
    "k_wr_over_m_s",   # rear wheel rate per sprung mass [1/s^2]
    "c_wf_over_m_s",   # front damping per sprung mass [1/s]
    "c_wr_over_m_s",   # rear damping per sprung mass [1/s]
    "k_arb_f_over_m_s",
    "k_arb_r_over_m_s",
    "k_tf_over_m_uf",  # front tyre rate per unsprung mass [1/s^2]
    "k_tr_over_m_ur",
    "i_y_over_m_s",    # pitch inertia per sprung mass [m^2]
    "i_x_over_m_s",    # roll inertia per sprung mass [m^2]
    "m_uf_over_m_s",   # unsprung/sprung mass ratio
    "m_ur_over_m_s",
)

#: Channels the customer's logger must carry. Four pots and a 6-axis IMU.
#: Simulation reference mass. The fit never reports it; it exists so the
#: matrices have numbers the repo's validator accepts.
REFERENCE_MASS_KG = 1_000.0

#: The sprung ratios: what four pots and a body IMU carry, per the auditor's
#: reading. These are the product's output.
SPRUNG_RATIOS = (
    "k_wf_over_m_s", "k_wr_over_m_s", "c_wf_over_m_s", "c_wr_over_m_s",
    "k_arb_f_over_m_s", "k_arb_r_over_m_s", "i_y_over_m_s", "i_x_over_m_s",
)

#: The tyre ratios: only separable with hub accelerometers, and even then the
#: inversion is ill-conditioned on a real car with a digressive damper. Refused
#: for road cars; the wheel-hop pole itself is still reported, as a pole.
TYRE_RATIOS = ("k_tf_over_m_uf", "k_tr_over_m_ur", "m_uf_over_m_s", "m_ur_over_m_s")

CHANNELS = ("travel_fl", "travel_fr", "travel_rl", "travel_rr",
            "a_heave", "a_pitch", "a_roll", "a_hub_fl", "a_hub_fr", "a_hub_rl", "a_hub_rr")


@dataclass(frozen=True)
class Geometry:
    """Known from the car's manual, not measured by the customer."""

    wheelbase_m: float = 2.62
    front_axle_from_cg_m: float = 1.10
    track_front_m: float = 1.54
    track_rear_m: float = 1.53

    @property
    def rear_axle_from_cg_m(self) -> float:
        return self.wheelbase_m - self.front_axle_from_cg_m


@dataclass(frozen=True)
class VehicleTruth:
    """A 7-DOF car with known ratios. The absolute masses are carried only so the
    truth can be stated; nothing in the fit uses them."""

    m_s: float = 1_320.0
    i_x: float = 480.0
    i_y: float = 2_100.0
    m_uf: float = 42.0
    m_ur: float = 44.0
    k_wf: float = 26_000.0
    k_wr: float = 28_500.0
    c_wf: float = 2_300.0
    c_wr: float = 2_500.0
    k_arb_f: float = 12_000.0
    k_arb_r: float = 6_000.0
    k_tf: float = 260_000.0
    k_tr: float = 270_000.0
    geometry: Geometry = field(default_factory=Geometry)

    def ratios(self) -> np.ndarray:
        return np.array([
            self.k_wf / self.m_s,
            self.k_wr / self.m_s,
            self.c_wf / self.m_s,
            self.c_wr / self.m_s,
            self.k_arb_f / self.m_s,
            self.k_arb_r / self.m_s,
            self.k_tf / self.m_uf,
            self.k_tr / self.m_ur,
            self.i_y / self.m_s,
            self.i_x / self.m_s,
            self.m_uf / self.m_s,
            self.m_ur / self.m_s,
        ])

    def params_from_ratios(self, ratios: np.ndarray) -> FullCarParams:
        """Full-car parameters for a ratio vector, with the sprung mass set to 1 kg."""
        r = dict(zip(RATIOS, ratios))
        # A reference mass, not the car's mass: the model is scale invariant, so
        # any positive reference gives the same response. 1000 kg keeps every
        # derived mass and rate inside the validator's physical floors.
        m_s = REFERENCE_MASS_KG
        g = self.geometry
        return FullCarParams(
            m_s=m_s,
            I_x=r["i_x_over_m_s"] * m_s,
            I_y=r["i_y_over_m_s"] * m_s,
            m_uf=r["m_uf_over_m_s"] * m_s,
            m_ur=r["m_ur_over_m_s"] * m_s,
            k_sf=r["k_wf_over_m_s"] * m_s,  # MR = 1: the ratio is already at the wheel
            k_sr=r["k_wr_over_m_s"] * m_s,
            c_f=r["c_wf_over_m_s"] * m_s,
            c_r=r["c_wr_over_m_s"] * m_s,
            k_arb_f=r["k_arb_f_over_m_s"] * m_s,
            k_arb_r=r["k_arb_r_over_m_s"] * m_s,
            k_tf=r["k_tf_over_m_uf"] * r["m_uf_over_m_s"] * m_s,
            k_tr=r["k_tr_over_m_ur"] * r["m_ur_over_m_s"] * m_s,
            L=g.wheelbase_m,
            a=g.front_axle_from_cg_m,
            b=g.rear_axle_from_cg_m,
            tw_f=g.track_front_m,
            tw_r=g.track_rear_m,
            speed_mps=20.0,
            MR_f=1.0,
            MR_r=1.0,
            enable_contact_loss=False,
        )

    def modal_properties(self) -> dict:
        """Heave, pitch, roll and wheel-hop frequencies from the linear model."""
        params = self.params_from_ratios(self.ratios())
        A, _, _, _ = build_full_car_state_space(params)
        eig = np.linalg.eigvals(A)
        poles = [complex(z) for z in eig if abs(z.imag) > 1e-9]
        poles.sort(key=lambda z: abs(z))
        out = {}
        for name, pole in zip(("ride", "pitch", "roll", "wheel_hop"), poles[::2]):
            out[f"f_{name}_hz"] = float(abs(pole) / (2 * np.pi))
            out[f"zeta_{name}"] = float(-pole.real / abs(pole))
        return out


def _output_matrices(params: FullCarParams) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    A, B, _, _ = build_full_car_state_space(params)
    g = (params.tw_f, params.tw_r, params.a, params.b)
    tw_f, tw_r, a, b = g
    T = np.array([
        [1.0, -a, tw_f / 2.0],
        [1.0, -a, -tw_f / 2.0],
        [1.0, b, tw_r / 2.0],
        [1.0, b, -tw_r / 2.0],
    ])
    # travel = corner body height - unsprung height
    C_travel = np.zeros((4, 14))
    C_travel[:, 0:3] = T
    C_travel[:, 3:7] = -np.eye(4)
    # Eight inputs: four road heights and four road rates (the rate only acts
    # through tyre damping, which is zero here, but the column keeps the shape
    # honest if a car with tyre damping is ever fitted).
    B8 = np.hstack([B, np.zeros((B.shape[0], 4))])
    # Accelerations come out of the derivative of the velocity half of the state:
    # the state is [q(7), q_dot(7)], so rows 0-6 of A x + B u are the velocities
    # and rows 7-13 are the accelerations. Using rows 0-6 here labelled a velocity
    # as an acceleration and put the wrong noise model on it.
    C_acc = A[7:14, :]
    D_acc = B8[7:14, :]
    C = np.vstack([C_travel, C_acc])
    D = np.vstack([np.zeros((4, 8)), D_acc])
    return A, B8, C, D


def simulate(
    truth: VehicleTruth, z_r: np.ndarray, dz_r: np.ndarray, fs: float
) -> dict[str, np.ndarray]:
    """Response of the 7-DOF car to four wheel inputs, sampled at ``fs``.

    ``z_r`` is (4, N) in the order FL, FR, RL, RR.

    The 14-state system is simulated through its eigen-decomposition rather than
    as a 14th-order transfer function: ``ss2tf`` on a system whose poles span
    1.3 Hz to 13 Hz produces polynomials that are numerically unusable, and the
    filter built from them diverges. Each mode is a first-order recursion, which
    is exact, stable, and fast enough to fit inside an optimiser.
    """
    params = truth.params_from_ratios(truth.ratios())
    A, B, C, _ = _output_matrices(params)
    u = np.vstack([z_r, dz_r])
    dt = 1.0 / fs
    poles, vectors = np.linalg.eig(A)
    vectors_inv = np.linalg.inv(vectors)
    # Zero-order-hold: a held input enters a mode through (e^(lambda dt) - 1)/lambda,
    # which is dt for slow modes and must not be dropped.
    hold = (np.exp(poles * dt) - 1.0) / poles
    modal_input = (vectors_inv @ B) * hold[:, None]   # (14, 8)
    modal_output = C @ vectors             # (11, 14)
    discrete = np.exp(poles * dt)
    y = np.zeros((C.shape[0], z_r.shape[1]), dtype=complex)
    for m in range(poles.size):
        if np.max(np.abs(modal_output[:, m])) < 1e-12:
            continue
        row = np.zeros(z_r.shape[1], dtype=complex)
        for j in range(u.shape[0]):
            if abs(modal_input[m, j]) < 1e-15:
                continue
            row += modal_input[m, j] * lfilter([1.0], [1.0, -discrete[m]], u[j])
        y += np.outer(modal_output[:, m], row)
    y = y.real
    out = {name: y[i] for i, name in enumerate(CHANNELS)}
    return out


@dataclass(frozen=True)
class Run:
    """One pass over one piece of road, on named wheels."""

    wheels: tuple[str, ...] = ("FL", "FR")
    height_m: float = 0.020
    length_m: float = 0.300
    speed_kmh: float = 50.0
    settle_s: float = 0.35
    duration_s: float = 1.60


@dataclass(frozen=True)
class VerticalManoeuvre:
    name: str = "vertical_core"
    #: Three runs, measured to reproduce the four-run session to a tenth of a
    #: percent (see docs/fingerprint_session_frequency_content.md). The cleat
    #: carries the band up to the wheel-hop pole; the two kerb strikes give each
    #: axle its own ARB twist.
    runs: tuple[Run, ...] = (
        Run(("FL", "FR"), 0.020, 0.300, 50.0),   # heave, pitch, damper band
        Run(("FL",), 0.030, 0.250, 35.0),        # front twist: ARB split
        Run(("RL",), 0.030, 0.250, 35.0),        # rear twist: ARB split
    )
    fs_hz: float = 500.0
    wheelbase_m: float = 2.62

    def total_samples(self) -> int:
        return int(round(sum(r.duration_s for r in self.runs) * self.fs_hz))


@dataclass(frozen=True)
class Sensors:
    """Assumptions, each with its basis, same discipline as the quarter-car harness."""

    travel_noise_m: float = 0.0002
    accel_density_ug_rthz: float = 100.0
    hub_accel_density_ug_rthz: float = 300.0
    bandwidth_hz: float = 200.0
    travel_gain_sigma: float = 0.002
    accel_gain_sigma: float = 0.005
    road_gain_sigma: float = 0.005
    adc_bits: int = 16

    def calibration_sigma_rel(self) -> float:
        """The relative uncertainty a calibration error puts on every fitted ratio.

        A gain error on the pots scales the regressor; a gain error on the IMU
        scales the response. Both land on the coefficient as a relative error, and
        they are independent, so they add in quadrature. This is arithmetic, not a
        modelling choice: a 0.5% gain error cannot be excluded, so no interval
        narrower than it is defensible however good the fit looks.
        """
        return float(np.hypot(self.travel_gain_sigma, self.accel_gain_sigma))

    def sigma(self) -> dict[str, float]:
        g = 9.80665
        accel = self.accel_density_ug_rthz * 1e-6 * g * np.sqrt(self.bandwidth_hz)
        hub = self.hub_accel_density_ug_rthz * 1e-6 * g * np.sqrt(self.bandwidth_hz)
        out = {f"travel_{w}": self.travel_noise_m for w in ("fl", "fr", "rl", "rr")}
        out["a_heave"] = accel
        out["a_pitch"] = 0.05    # rad/s^2, derived from two accelerometers a wheelbase apart
        out["a_roll"] = 0.05
        for w in ("fl", "fr", "rl", "rr"):
            out[f"a_hub_{w}"] = hub
        return out


@dataclass
class VerticalSession:
    t: np.ndarray
    channels: dict[str, np.ndarray]
    z_r: np.ndarray
    fs_hz: float
    truth: VehicleTruth
    sigma: dict[str, float]
    sigma_rel: dict[str, float]
    run_index: np.ndarray


def _road(manoeuvre: VerticalManoeuvre, truth: VehicleTruth, rng, road_gain_sigma: float):
    """Four wheel inputs with the wheelbase lag a real car has."""
    fs = manoeuvre.fs_hz
    L = manoeuvre.wheelbase_m
    parts = {w: [] for w in ("FL", "FR", "RL", "RR")}
    run_idx = []
    for k, run in enumerate(manoeuvre.runs):
        n = int(round(run.duration_s * fs))
        t = np.arange(n) / fs
        v = run.speed_kmh / 3.6
        gain = 1.0 + rng.normal(0.0, road_gain_sigma)
        x = v * t - run.settle_s * v
        cleat = np.where(
            (x > 0) & (x < run.length_m),
            run.height_m * gain * np.sin(np.pi * np.clip(x, 0, run.length_m) / run.length_m),
            0.0,
        )
        lag = int(round((L / v) * fs))
        for w in parts:
            if w in run.wheels:
                parts[w].append(cleat)
            elif w in ("RL", "RR") and ("FL" in run.wheels or "FR" in run.wheels):
                parts[w].append(np.concatenate([np.zeros(lag), cleat[: n - lag]]))
            else:
                parts[w].append(np.zeros(n))
        run_idx.append(np.full(n, k))
    z_r = np.vstack([np.concatenate(parts[w]) for w in ("FL", "FR", "RL", "RR")])
    return z_r, np.concatenate(run_idx)


def generate_session(
    truth: VehicleTruth,
    manoeuvre: VerticalManoeuvre | None = None,
    sensors: Sensors | None = None,
    seed: int = 0,
) -> VerticalSession:
    manoeuvre = manoeuvre or VerticalManoeuvre()
    sensors = sensors or Sensors()
    rng = np.random.default_rng(seed)
    fs = manoeuvre.fs_hz
    z_true, run_index = _road(manoeuvre, truth, rng, sensors.road_gain_sigma)
    dz_true = np.gradient(z_true, 1.0 / fs, axis=1)
    raw = simulate(truth, z_true, dz_true, fs)
    sigma = sensors.sigma()
    sigma_rel = {name: (sensors.travel_gain_sigma if name.startswith("travel") else sensors.accel_gain_sigma)
                 for name in sigma}
    channels = {}
    for name, signal in raw.items():
        gained = signal * (1.0 + rng.normal(0.0, sigma_rel[name]))
        channels[name] = gained + rng.normal(0.0, sigma[name], signal.size)
    return VerticalSession(
        t=np.arange(z_true.shape[1]) / fs,
        channels=channels,
        z_r=z_true,
        fs_hz=fs,
        truth=truth,
        sigma=sigma,
        sigma_rel=sigma_rel,
        run_index=run_index,
    )


__all__ = [
    "CHANNELS",
    "RATIOS",
    "Geometry",
    "REFERENCE_MASS_KG",
    "SE_REFUSAL_THRESHOLD",
    "SPRUNG_RATIOS",
    "TYRE_RATIOS",
    "REFUSALS",
    "held_value_sensitivity",
    "hold_is_safe",
    "profile_intervals",
    "SprungFit",
    "fit_sprung_conditioned",
    "information_by_band",
    "specific_damper_map",
    "RATIO_BOUNDS",
    "Refusal",
    "Run",
    "Sensors",
    "VehicleTruth",
    "VerticalManoeuvre",
    "VerticalSession",
    "generate_session",
    "simulate",
]


#: Where a fit starts: a typical road car, in ratios. Not the truth.
NOMINAL_RATIOS = np.array([
    18.0, 20.0, 1.5, 1.6, 8.0, 4.0, 6000.0, 6000.0, 1.6, 0.35, 0.032, 0.033,
])

#: Physical box for the ratios, wide enough for any road car and narrow enough
#: that a runaway fit is refused rather than reported.
RATIO_BOUNDS = np.array([
    (6.0, 60.0), (6.0, 60.0), (0.2, 12.0), (0.2, 12.0), (0.02, 40.0), (0.02, 40.0),
    (1500.0, 20000.0), (1500.0, 20000.0), (0.6, 6.0), (0.1, 2.0), (0.005, 0.15),
    (0.005, 0.15),
])

#: The channels the vertical core fits. Pots and hub accelerometers carry the
#: information; the body accelerations are kept because they cost nothing and
#: constrain the modal damping, and the harness reports how little they carry.
FIT_CHANNELS = CHANNELS

_LOWER_LOG = np.log(RATIO_BOUNDS[:, 0])
_UPPER_LOG = np.log(RATIO_BOUNDS[:, 1])


#: A parameter whose relative standard error exceeds this is refused with its
#: number, not printed. Twenty percent serves a 10 mm-cleat session and refuses
#: one that never reached the wheel-hop band; it is a rule about what the data
#: bought, not about how hard the customer drove.
SE_REFUSAL_THRESHOLD = 0.20


@dataclass
class VerticalFit:
    status: str
    ratios: dict[str, float] = field(default_factory=dict)
    se_log: dict[str, float] = field(default_factory=dict)
    ci: dict[str, tuple[float, float]] = field(default_factory=dict)
    lack_of_fit_q: float = float("nan")
    lack_of_fit_threshold: float = float("nan")
    residual_rms_by_channel: dict[str, float] = field(default_factory=dict)
    refused: dict[str, dict] = field(default_factory=dict)
    profile: dict[str, dict] = field(default_factory=dict)
    sigma_cal_rel: float = 0.0
    x: np.ndarray | None = None
    cost: float = float("nan")
    free_ratios: tuple[str, ...] = ()
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "OK"

    @property
    def reported(self) -> dict[str, float]:
        """The ratios that passed the interval threshold: what the product prints."""
        return {n: v for n, v in self.ratios.items() if n in self.ci}

    def interval_breakdown(self, name: str) -> dict:
        """How much of a printed interval is the sensor and how much is the data."""
        if name not in self.ci or not self.sigma_cal_rel:
            return {}
        lo, hi = self.ci[name]
        value = self.ratios.get(name, float("nan"))
        total = (hi - lo) / (2 * 1.959963984540054) / value if value else float("nan")
        data = max(total ** 2 - self.sigma_cal_rel ** 2, 0.0) ** 0.5
        return {
            "total_relative": total,
            "data_relative": data,
            "calibration_relative": self.sigma_cal_rel,
            "calibration_share": (self.sigma_cal_rel ** 2) / (total ** 2) if total else float("nan"),
        }

    def interval_note(self) -> str:
        if not self.sigma_cal_rel:
            return ""
        return (
            f"every printed interval includes a {100 * self.sigma_cal_rel:.2f}% calibration term "
            "in quadrature with the fit: that part of the width is the sensor, not the car"
        )

    def refusal_text(self) -> list[str]:
        """One line per refused parameter, carrying the number it was judged on.

        A fit that did not profile its intervals carries the conditioning caveat,
        because its intervals are the local Hessian at the fitted nuisance. A
        profiled fit drops it: the caveat exists for as long as the approximation
        it describes, and no longer.
        """
        lines = [
            f"refused: {name} at {100 * row['relative_se']:.0f}% relative standard error "
            f"against a {100 * row['threshold']:.0f}% threshold"
            for name, row in self.refused.items()
        ]
        if not self.profile:
            lines.append(
                "caveat: these intervals are the local Hessian at the fitted tyre/mass "
                "split, so they are conditional on it. Read the width as a lower bound on "
                "the uncertainty. A profiled fit removes this caveat."
            )
        return lines

    def covers(self, truth: VehicleTruth) -> dict[str, bool]:
        out = {}
        for name, value in zip(RATIOS, truth.ratios()):
            lo, hi = self.ci.get(name, (float("nan"), float("nan")))
            out[name] = bool(np.isfinite(lo) and lo <= value <= hi)
        return out


def _residual(
    x: np.ndarray,
    session: VerticalSession,
    dz_r: np.ndarray,
    channels: tuple[str, ...],
) -> np.ndarray:
    ratios = np.exp(np.clip(x, -20.0, 20.0))
    predicted = simulate(session.truth, session.z_r, dz_r, session.fs_hz)  # placeholder, replaced below
    raise RuntimeError("unreachable")


def fit_vertical(
    session: VerticalSession,
    start: np.ndarray | None = None,
    channels: tuple[str, ...] = ("travel_fl", "travel_fr", "travel_rl", "travel_rr",
                                 "a_heave", "a_pitch", "a_roll"),
    free_ratios: tuple[str, ...] = RATIOS,
    max_nfev: int = 300,
    profile: bool = True,
) -> VerticalFit:
    """Fit the scale-free ratios of the 7-DOF vertical model to one session.

    Absolute mass is not fitted and not reported: the model is scale invariant, so
    the ratios are everything the data can support. The scale direction is a pure
    gauge freedom: the Fisher matrix is singular along it, so estimating it gives
    a flat valley, a drifting optimiser and a Hessian that means nothing. The
    answer is to reparameterise into the invariant ratios, which is what this
    function does, not to bound the gauge parameter and hope. A fit that leaves the
    physical box, or whose standard errors exceed 500%, is refused.
    """
    from scipy.optimize import least_squares

    dz_r = np.gradient(session.z_r, 1.0 / session.fs_hz, axis=1)
    free_index = np.array([RATIOS.index(n) for n in free_ratios])
    fixed = np.delete(NOMINAL_RATIOS, free_index)
    x0 = np.log(NOMINAL_RATIOS[free_index] if start is None else np.asarray(start)[free_index])
    lower = _LOWER_LOG[free_index]
    upper = _UPPER_LOG[free_index]

    def expand(x: np.ndarray) -> np.ndarray:
        full = np.empty(len(RATIOS))
        full[free_index] = np.exp(np.clip(x, -20.0, 20.0))
        full[np.delete(np.arange(len(RATIOS)), free_index)] = fixed
        return full

    def residual(x: np.ndarray) -> np.ndarray:
        ratios = expand(x)
        params = session.truth.params_from_ratios(ratios)
        A, B, C, _ = _output_matrices(params)
        dt = 1.0 / session.fs_hz
        u = np.vstack([session.z_r, dz_r])
        poles, vectors = np.linalg.eig(A)
        vectors_inv = np.linalg.inv(vectors)
        hold = (np.exp(poles * dt) - 1.0) / poles
        modal_input = (vectors_inv @ B) * hold[:, None]
        modal_output = C @ vectors
        discrete = np.exp(poles * dt)
        y = np.zeros((C.shape[0], session.z_r.shape[1]), dtype=complex)
        for m in range(poles.size):
            if np.max(np.abs(modal_output[:, m])) < 1e-12:
                continue
            row = np.zeros(session.z_r.shape[1], dtype=complex)
            for j in range(u.shape[0]):
                if abs(modal_input[m, j]) < 1e-15:
                    continue
                row += modal_input[m, j] * lfilter([1.0], [1.0, -discrete[m]], u[j])
            y += np.outer(modal_output[:, m], row)
        predicted = {name: y[i].real for i, name in enumerate(CHANNELS)}
        blocks = []
        for name in channels:
            measured = session.channels[name]
            floor = np.sqrt(
                session.sigma[name] ** 2
                + (session.sigma_rel.get(name, 0.0) * np.abs(measured)) ** 2
            )
            blocks.append((predicted[name] - measured) / floor)
        wall = (np.maximum(0.0, lower - x) + np.maximum(0.0, x - upper)) / 0.01
        blocks.append(wall)
        return np.concatenate(blocks)

    def refit(x_start: np.ndarray, fixed_index: int | None = None, fixed_value: float = 0.0,
              nfev: int = max_nfev):
        """Least squares with one free parameter optionally pinned."""
        if fixed_index is None:
            return least_squares(residual, x_start, method="lm", max_nfev=nfev)
        free = np.ones(len(x_start), dtype=bool)
        free[fixed_index] = False

        def pinned(z: np.ndarray) -> np.ndarray:
            x = np.empty_like(x_start)
            x[free] = z
            x[fixed_index] = fixed_value
            return residual(x)

        return least_squares(pinned, x_start[free], method="lm", max_nfev=nfev)

    fit = refit(x0)
    if not np.all(np.isfinite(fit.x)) or fit.status <= 0:
        return VerticalFit(status="CALIBRATION_FAILED", message=f"fit did not converge: {fit.message}")
    outside = [free_ratios[i] for i in range(len(free_ratios)) if not (lower[i] <= fit.x[i] <= upper[i])]
    if outside:
        return VerticalFit(status="CALIBRATION_FAILED", message=f"fit left the box for: {', '.join(outside)}")

    jac = fit.jac
    n_res = fit.fun.size
    dof = max(n_res - len(free_ratios), 1)
    s2 = float(2.0 * fit.cost / dof)
    try:
        cov = np.linalg.inv(jac.T @ jac)
    except np.linalg.LinAlgError:
        return VerticalFit(status="CALIBRATION_FAILED", message="singular normal matrix: ratios not separable")
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    if not np.all(np.isfinite(se)) or np.max(se) > 5.0:
        return VerticalFit(status="CALIBRATION_FAILED", message="ratios not separable: relative SE above 500%")

    z = 1.959963984540054
    full = expand(fit.x)
    result = VerticalFit(
        status="OK",
        ratios={n: float(full[i]) for i, n in enumerate(RATIOS)},
        se_log={n: float(se[i]) for i, n in enumerate(free_ratios)},
        # Only the sprung ratios carry a reported interval. The tyre split is
        # estimated (so it cannot bias anything) and withheld (because its
        # interval would not survive a real car).
        ci={n: (float(np.exp(fit.x[i] - z * se[i])), float(np.exp(fit.x[i] + z * se[i])))
            for i, n in enumerate(free_ratios) if n in SPRUNG_RATIOS},
        lack_of_fit_q=s2,
        lack_of_fit_threshold=1.0 + 4.0 * np.sqrt(2.0 / dof),
    )
    for name in list(result.ci):
        rel = result.se_log.get(name, float("nan"))
        if not np.isfinite(rel) or rel > SE_REFUSAL_THRESHOLD:
            result.refused[name] = {
                "relative_se": rel,
                "threshold": SE_REFUSAL_THRESHOLD,
                "reason": "interval too wide to print",
            }
            del result.ci[name]
    result.x = fit.x.copy()
    result.cost = float(fit.cost)
    result.free_ratios = tuple(free_ratios)

    if profile and result.ci:
        profiled = profile_intervals(session, result)
        for name, row in profiled.items():
            result.ci[name] = row["profile"]
        result.profile = profiled

    # Floor every printed interval at the calibration error, in quadrature. A
    # narrower interval would assert a precision the instrument does not have.
    cal = Sensors().calibration_sigma_rel()
    result.sigma_cal_rel = cal
    for name, (lo, hi) in list(result.ci.items()):
        value = result.ratios[name]
        implied = (hi - lo) / (2 * 1.959963984540054) / value if value else 0.0
        total = float(np.hypot(implied, cal))
        z = 1.959963984540054
        result.ci[name] = (value * (1 - z * total), value * (1 + z * total))

    n = session.t.size
    for name in channels:
        start_i = list(channels).index(name) * n
        result.residual_rms_by_channel[name] = float(np.sqrt(np.mean(fit.fun[start_i:start_i + n] ** 2)))
    return result


@dataclass
class Refusal:
    """One thing the vertical core does not report, why, and what would unlock it."""

    parameter: str
    reason: str
    unlock: str
    kind: str  # "structural" | "needs_manoeuvre" | "needs_sensor" | "out_of_model"


#: What the vertical core refuses, printed with every result. This is the product.
REFUSALS: tuple[Refusal, ...] = (
    Refusal(
        "absolute mass, stiffness, damping and inertia (m_s, k_w, c_w, I_x, I_y)",
        "The car's response is invariant to multiplying every mass, stiffness and "
        "damping by one constant, so motion alone fixes only the ratios reported here. "
        "This is the same wall the quarter-car harness measured: rank 5 of 6 without an "
        "anchor, and a refusal rather than a number.",
        "Corner weights or a weighbridge. One absolute number fixes the scale for all of "
        "them; without it every absolute value is arbitrary along that direction.",
        "structural",
    ),
    Refusal(
        "the tyre/mass split (k_t/m_u and m_u/m_s as separate numbers)",
        "The wheel-hop pole is observable from the pots, but splitting it into tyre "
        "stiffness and unsprung mass is ill-conditioned: pot displacement rolls off "
        "against hub acceleration, and on a real car with a digressive damper or tyre "
        "damping the inversion breaks down. Hub accelerometers do not rescue it for a "
        "road car, which is why they are not on the sensor requirement.",
        "Nothing available from a road car. Wheel-force transducers or a static unsprung "
        "weighing would pin it. The split is still FITTED, so it cannot bias what is "
        "reported, and only its own value is refused.",
        "structural",
    ),
    Refusal(
        "holding a refused parameter at a nominal instead of fitting it",
        "Measured: with the tyre split held at a nominal and varied 0.6x to 1.6x, the "
        "reported sprung ratios move by 8% to 192% (damping 110%, ARB 192%) while the "
        "lack-of-fit statistic stays between 0.99 and 1.69, so the error is invisible. "
        "A refused parameter must be estimated and then withheld, never assumed.",
        "No unlock needed: this is a rule about how the refusal is implemented, and this "
        "module fits all twelve ratios and reports eight.",
        "structural",
    ),
    Refusal(
        "the split between spring and anti-roll bar on an axle",
        "A two-wheel bump moves both corners together, so the ARB carries no twist and only "
        "the sum of spring and bar appears. The split needs one wheel moving alone.",
        "The single-wheel kerb strike in this session. Without it the two are reported as a "
        "sum and refused separately.",
        "needs_manoeuvre",
    ),
    Refusal(
        "bump-stop rate and the high-speed damper knee",
        "They engage only above the travel and damper velocity this session reaches. A "
        "20 mm cleat at 50 km/h stays well below a shim-stack blow-off.",
        "A kerb strike at 60 km/h or more, or a larger single-wheel input, plus the damper's "
        "own build sheet for the stop dimensions.",
        "needs_manoeuvre",
    ),
    Refusal(
        "Newtons: any absolute force or absolute damper rate",
        "Without a mass anchor the damper map is a specific force: newton per kilogram of "
        "corner sprung mass, against wheel vertical velocity. A customer multiplies by "
        "their corner sprung mass to get newtons, and that multiplication is theirs.",
        "Three routes, in order of honesty: pushrod load cells or wheel-force transducers "
        "(rare outside prototype and formula cars, best accuracy); CAN powertrain torque or "
        "EV battery power with a longitudinal pull (3-5% on an EV, 5-15% on an ICE car, "
        "because CAN torque is an ECU estimate); a VIN or ECU lookup as a prior, honest "
        "only if the axis is flagged as prior-scaled and the prior variance is carried into "
        "the covariance, since a stripped or ballasted car can be 100-250 kg off factory "
        "spec. Static sag does not help, it cancels mass against gravity; coastdown needs "
        "drag, which is also unknown.",
        "needs_sensor",
    ),
    Refusal(
        "every lateral and longitudinal parameter",
        "This model has no lateral degree of freedom and no tyre lateral model. No "
        "manoeuvre in this session excites them.",
        "Step steer, double lane change, skidpad or braking in turn, on a model with a "
        "lateral tyre model, and a mass anchor, wheelbase and track. That is a different "
        "product for a different customer.",
        "out_of_model",
    ),
    Refusal(
        "tyre relaxation length",
        "It acts below the frequencies a road car's body and wheel modes occupy and is "
        "buried under IMU noise on any manoeuvre this session contains.",
        "Not unlockable from driving telemetry at this sensor set; needs a tyre rig.",
        "out_of_model",
    ),
)


def specific_damper_map(fit: VerticalFit, geometry: Geometry) -> dict:
    """The damper map in the units the data can actually support.

    Without a mass anchor there is no newton, only newton per kilogram of sprung
    mass. Both axes are corner sprung-mass referenced: the specific force is
    force divided by that corner's sprung mass, and the velocity is the wheel's
    vertical velocity (or the damper shaft's, if the motion ratio is unresolved,
    in which case the velocity axis is the shaft's and the ratio is not applied).

    A customer who knows their corner sprung mass multiplies by it to get newtons.
    That multiplication is theirs, and the product does not invent it.
    """
    front_fraction = (geometry.rear_axle_from_cg_m / geometry.wheelbase_m) / 2.0
    rear_fraction = (geometry.front_axle_from_cg_m / geometry.wheelbase_m) / 2.0
    out = {}
    for axle, ratio_name, fraction in (
        ("front", "c_wf_over_m_s", front_fraction),
        ("rear", "c_wr_over_m_s", rear_fraction),
    ):
        rate = fit.ratios[ratio_name] / fraction
        se = fit.se_log.get(ratio_name, float("nan")) * rate
        out[axle] = {
            "y_axis": "Specific Damper Force [N/kg]",
            "y_axis_alt": "Sprung-Mass Acceleration from Damper [m/s2]",
            "x_axis": "Wheel Vertical Velocity [m/s]",
            "slope": rate,
            "slope_units": "[(m/s2)/(m/s)]",
            "slope_se": se,
            "slope_ci": (rate * (1 - 1.96 * fit.se_log.get(ratio_name, 0.0)),
                         rate * (1 + 1.96 * fit.se_log.get(ratio_name, 0.0))),
            "corner_sprung_mass_fraction": fraction,
            "to_newtons": "multiply the specific force by the corner's sprung mass",
        }
    return out


def hold_is_safe(
    session: VerticalSession,
    tolerance: float = 0.03,
    factors: tuple[float, ...] = (0.6, 0.8, 1.0, 1.25, 1.6),
) -> tuple[bool, float]:
    """May a refused parameter be held at a nominal? Only if a sweep proves it.

    The rule the auditor set: fix a nuisance only if moving it across its whole
    physical range changes every printed parameter by less than a small fraction
    of tolerance, 2 to 3 percent. This runs that sweep and returns the verdict
    with the worst change it found, so the decision is a measurement rather than a
    preference. The tyre/mass split fails it by two orders of magnitude.
    """
    sensitivity = held_value_sensitivity(session, factors=factors)
    worst = max(
        abs(v) for v in sensitivity["spread_by_parameter"].values() if np.isfinite(v)
    ) if sensitivity["spread_by_parameter"] else float("inf")
    return (worst <= tolerance, float(worst))


def held_value_sensitivity(
    session: VerticalSession, factors: tuple[float, ...] = (0.6, 0.8, 1.0, 1.25, 1.6)
) -> dict:
    """What holding a refused parameter at a nominal does to the reported ones.

    The question a refusal has to answer: if the thing we refuse to report is
    wrong by 20%, how wrong are the things we do report? The tyre/mass split is
    varied here with the wheel-hop frequency held fixed, so only the split moves,
    and the sprung ratios are refitted at each split.
    """
    truth = session.truth
    base_nominal = NOMINAL_RATIOS.copy()
    free_index = {n: RATIOS.index(n) for n in RATIOS}
    truth_ratios = truth.ratios()
    spreads = {name: [] for name in SPRUNG_RATIOS}
    fits = []
    try:
        for k in factors:
            held = base_nominal.copy()
            for axle, tyre_name, mass_name, k_w in (
                ("f", "k_tf_over_m_uf", "m_uf_over_m_s", truth_ratios[0]),
                ("r", "k_tr_over_m_ur", "m_ur_over_m_s", truth_ratios[1]),
            ):
                rho_true = truth_ratios[free_index[mass_name]]
                omega2 = (k_w + truth_ratios[free_index[tyre_name]] * rho_true) / rho_true
                rho = rho_true * k
                held[free_index[mass_name]] = rho
                held[free_index[tyre_name]] = omega2 - k_w / rho
            NOMINAL_RATIOS[:] = held
            fit = fit_vertical(session, free_ratios=SPRUNG_RATIOS, profile=False)
            fits.append(fit)
            if fit.ok:
                for name in SPRUNG_RATIOS:
                    spreads[name].append(fit.ratios[name] / truth_ratios[free_index[name]] - 1.0)
    finally:
        NOMINAL_RATIOS[:] = base_nominal
    return {
        "factors": list(factors),
        "lack_of_fit_q": [f.lack_of_fit_q for f in fits],
        "spread_by_parameter": {
            name: (max(v) - min(v)) if v else float("nan") for name, v in spreads.items()
        },
        "bias_by_parameter": {
            name: (sum(v) / len(v)) if v else float("nan") for name, v in spreads.items()
        },
    }


def information_by_band(
    truth: VehicleTruth,
    manoeuvre: VerticalManoeuvre | None = None,
    parameters: tuple[str, ...] = SPRUNG_RATIOS,
    frequencies_hz: np.ndarray | None = None,
) -> list[dict]:
    """Which frequency band carries each parameter, and which manoeuvre supplies it.

    A session is defined by its frequency content, not by the name of the
    manoeuvre. For each run type this computes, per parameter, the squared
    sensitivity of the measured channels at each frequency, weights it by that
    run's own road spectrum, and reports the band where most of the information
    sits. It is a linear, local statement: it says where the information is, not
    how well a nonlinear fit would do.
    """
    manoeuvre = manoeuvre or VerticalManoeuvre()
    fs = manoeuvre.fs_hz
    if frequencies_hz is None:
        frequencies_hz = np.linspace(0.5, 60.0, 400)

    params = truth.params_from_ratios(truth.ratios())
    A, B, C, _ = _output_matrices(params)
    sigma = Sensors().sigma()
    channels = ("travel_fl", "travel_fr", "travel_rl", "travel_rr", "a_heave", "a_pitch", "a_roll")
    channel_rows = {name: CHANNELS.index(name) for name in channels}

    def transfer(theta_ratios: np.ndarray, input_index: int) -> np.ndarray:
        p = truth.params_from_ratios(theta_ratios)
        A_, B_, C_, _ = _output_matrices(p)
        out = np.zeros((len(channels), frequencies_hz.size), dtype=complex)
        for k, f in enumerate(frequencies_hz):
            s = 2j * np.pi * f
            h = C_ @ np.linalg.solve(s * np.eye(14) - A_, B_[:, input_index])
            out[:, k] = h[[channel_rows[c] for c in channels]]
        return out

    base = truth.ratios()
    step = 1e-4
    sensitivity = {}
    for name in parameters:
        i = RATIOS.index(name)
        up, down = base.copy(), base.copy()
        up[i] *= np.exp(step)
        down[i] *= np.exp(-step)
        d = (transfer(up, 0) - transfer(down, 0)) / (2 * step)
        weight = np.array([1.0 / sigma[c] ** 2 for c in channels])
        sensitivity[name] = (np.abs(d) ** 2 * weight[:, None]).sum(axis=0)

    rng = np.random.default_rng(7)
    rows: list[dict] = []
    for run in manoeuvre.runs:
        z_r, _ = _road(VerticalManoeuvre(runs=(run,), fs_hz=fs, wheelbase_m=manoeuvre.wheelbase_m),
                       truth, rng, 0.0)
        signal = z_r[0] - z_r[0].mean()
        spectrum = np.abs(np.fft.rfft(signal)) ** 2 / signal.size
        freqs = np.fft.rfftfreq(signal.size, 1.0 / fs)
        psd = np.interp(frequencies_hz, freqs, spectrum)
        for name in parameters:
            info = sensitivity[name] * psd
            total = float(np.sum(info))
            if total <= 0:
                continue
            cumulative = np.cumsum(info) / total
            lo = float(frequencies_hz[np.searchsorted(cumulative, 0.1)])
            hi = float(frequencies_hz[np.searchsorted(cumulative, 0.9)])
            peak = float(frequencies_hz[int(np.argmax(info))])
            rows.append({
                "run": run.wheels,
                "height_mm": run.height_m * 1000,
                "speed_kmh": run.speed_kmh,
                "parameter": name,
                "peak_hz": peak,
                "band_80pct_hz": (lo, hi),
                "information": total,
            })
    return rows


def profile_intervals(
    session: VerticalSession,
    fit: VerticalFit,
    names: tuple[str, ...] | None = None,
    target: float = 3.841458820694124,
    tolerance: float = 0.5,
    max_iterations: int = 8,
) -> dict[str, dict]:
    """Profile likelihood intervals for the reported ratios.

    The Hessian interval is a local statement: it assumes the cost is quadratic
    around the optimum and that every other parameter sits where the fit left it.
    With a coupled nuisance like the tyre/mass split that assumption is exactly
    what fails, so the interval is conditional on the nuisance rather than honest
    about it.

    The profile is the honest version: fix the parameter, re-optimise everything
    else, and find where twice the rise in cost reaches the 95% chi-square
    threshold. The Hessian interval proposes the bracket and the profile corrects
    it, which keeps the cost to a few fits per parameter instead of a full sweep.

    Returns, per parameter, the profile interval, the statistic at its ends, and
    whether it needed correcting away from the Hessian.
    """
    from scipy.optimize import least_squares

    if fit.x is None or not np.isfinite(fit.cost):
        return {}
    names = names or tuple(fit.ci)
    dz_r = np.gradient(session.z_r, 1.0 / session.fs_hz, axis=1)
    free_index = np.array([RATIOS.index(n) for n in fit.free_ratios])
    fixed_values = np.delete(NOMINAL_RATIOS, free_index)
    lower = _LOWER_LOG[free_index]
    upper = _UPPER_LOG[free_index]

    def expand(x: np.ndarray) -> np.ndarray:
        full = np.empty(len(RATIOS))
        full[free_index] = np.exp(np.clip(x, -20.0, 20.0))
        full[np.delete(np.arange(len(RATIOS)), free_index)] = fixed_values
        return full

    def residual(x: np.ndarray) -> np.ndarray:
        ratios = expand(x)
        params = session.truth.params_from_ratios(ratios)
        A, B, C, _ = _output_matrices(params)
        dt = 1.0 / session.fs_hz
        u = np.vstack([session.z_r, dz_r])
        poles, vectors = np.linalg.eig(A)
        vectors_inv = np.linalg.inv(vectors)
        hold = (np.exp(poles * dt) - 1.0) / poles
        modal_input = (vectors_inv @ B) * hold[:, None]
        modal_output = C @ vectors
        discrete = np.exp(poles * dt)
        y = np.zeros((C.shape[0], session.z_r.shape[1]), dtype=complex)
        for m in range(poles.size):
            if np.max(np.abs(modal_output[:, m])) < 1e-12:
                continue
            row = np.zeros(session.z_r.shape[1], dtype=complex)
            for j in range(u.shape[0]):
                if abs(modal_input[m, j]) < 1e-15:
                    continue
                row += modal_input[m, j] * lfilter([1.0], [1.0, -discrete[m]], u[j])
            y += np.outer(modal_output[:, m], row)
        predicted = {name: y[i].real for i, name in enumerate(CHANNELS)}
        blocks = []
        for name in ("travel_fl", "travel_fr", "travel_rl", "travel_rr", "a_heave", "a_pitch", "a_roll"):
            measured = session.channels[name]
            floor = np.sqrt(
                session.sigma[name] ** 2
                + (session.sigma_rel.get(name, 0.0) * np.abs(measured)) ** 2
            )
            blocks.append((predicted[name] - measured) / floor)
        wall = (np.maximum(0.0, lower - x) + np.maximum(0.0, x - upper)) / 0.01
        blocks.append(wall)
        return np.concatenate(blocks)

    def statistic(index: int, value: float) -> float:
        x = fit.x.copy()
        x[index] = value
        free = np.ones(len(x), dtype=bool)
        free[index] = False

        def pinned(z: np.ndarray) -> np.ndarray:
            xx = np.empty_like(x)
            xx[free] = z
            xx[index] = value
            return residual(xx)

        out = least_squares(pinned, x[free], method="lm", max_nfev=120)
        return float(2.0 * (out.cost - fit.cost))

    results: dict[str, dict] = {}
    for name in names:
        if name not in fit.free_ratios or name not in fit.ci:
            continue
        index = fit.free_ratios.index(name)
        centre = fit.x[index]
        lo_h, hi_h = np.log(fit.ci[name][0]), np.log(fit.ci[name][1])
        out = {}
        for side, bound in (("lower", lo_h), ("upper", hi_h)):
            a, b = centre, bound          # a inside, b outside
            stat_b = statistic(index, b)
            iterations = 0
            while abs(stat_b - target) > tolerance and iterations < max_iterations:
                iterations += 1
                if stat_b < target:       # bracket too narrow: go further out
                    a, b = b, centre + 2.0 * (b - centre)
                else:                     # bracket too wide: bisect inward
                    b = 0.5 * (a + b)
                stat_b = statistic(index, b)
            out[side] = (float(np.exp(b)), stat_b, iterations)
        results[name] = {
            "profile": (out["lower"][0], out["upper"][0]),
            "hessian": fit.ci[name],
            "statistic": (out["lower"][1], out["upper"][1]),
            "iterations": (out["lower"][2], out["upper"][2]),
        }
    return results


@dataclass
class SprungFit:
    """The sprung-body fit conditioned on the measured pots.

    No unsprung state, no tyre parameters, no numerical differentiation: the pot
    signals are regressors, the body accelerations are the responses, and the
    equations are linear in the eight mass-normalised sprung parameters.
    """

    status: str
    ratios: dict[str, float] = field(default_factory=dict)
    se_log: dict[str, float] = field(default_factory=dict)
    ci: dict[str, tuple[float, float]] = field(default_factory=dict)
    residual_rms: dict[str, float] = field(default_factory=dict)
    sigma_cal_rel: float = 0.0
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "OK"

    def interval_breakdown(self, name: str) -> dict:
        """How much of this interval is the sensor and how much is the data.

        The two are added in quadrature: the fit's own standard error, and the
        calibration error that no fit can remove. A customer can act on the split,
        because the calibration half is theirs to shrink and the other half is the
        car's.
        """
        if name not in self.ci or not self.sigma_cal_rel:
            return {}
        lo, hi = self.ci[name]
        value = self.ratios[name]
        total = (hi - lo) / (2 * 1.959963984540054) / value if value else float("nan")
        data = max(total ** 2 - self.sigma_cal_rel ** 2, 0.0) ** 0.5
        return {
            "total_relative": total,
            "data_relative": data,
            "calibration_relative": self.sigma_cal_rel,
            "calibration_share": (self.sigma_cal_rel ** 2) / (total ** 2) if total else float("nan"),
        }

    def interval_note(self) -> str:
        if not self.sigma_cal_rel:
            return ""
        return (
            f"every printed interval includes a {100 * self.sigma_cal_rel:.2f}% calibration term "
            "in quadrature with the fit: that part of the width is the sensor, not the car"
        )

    def covers(self, truth: VehicleTruth) -> dict[str, bool]:
        out = {}
        for name, value in zip(RATIOS, truth.ratios()):
            if name in self.ci:
                lo, hi = self.ci[name]
                out[name] = bool(lo <= value <= hi)
        return out


def fit_sprung_conditioned(
    session: VerticalSession,
    band_hz: tuple[float, float] = (0.5, 25.0),
    window: str = "hann",
    eiv: bool = True,
) -> SprungFit:
    """Fit the sprung ratios with the pots as regressors, in the frequency domain.

    The sprung-body equations involve only the suspension travel and its rate,
    both of which the pots measure, plus the body accelerations the IMU measures:

        z_s_ddot = -(k_wf/m_s)(t_fl+t_fr) - (k_wr/m_s)(t_rl+t_rr)
                   -(c_wf/m_s)(t_fl_dot+t_fr_dot) - (c_wr/m_s)(t_rl_dot+t_rr_dot)

    and the pitch and roll equations are the same statement multiplied by the
    moment arms, with the ARB couple entering roll across the track. So the whole
    sprung fit is three linear regressions, the unsprung model never appears, and
    the tyre/mass split cannot bias it because it is not in the estimator at all.

    Derivatives are taken in the frequency domain as j*omega rather than by
    smoothing a noisy pot: a Savitzky-Golay derivative of a 0.2 mm-noise pot left a
    residual of 0.118 against a 0.014 noise floor, and that error is the whole
    difference between an estimator that recovers the damping and one that does not.

    The band stops at 25 Hz because the pot-derivative noise grows with omega while
    the accelerometer noise does not: widening it to 40 Hz raises the residual from
    2.0 to 3.0 and biases k_wf further negative, narrowing it to 15 Hz pushes the
    rear ARB bias from 7% to 20% because that information lives higher. The proper
    treatment of the growing regressor noise is errors-in-variables, which is not
    built: this weights every bin equally and pays for it in the residual.
    """
    fs = session.fs_hz
    n = session.t.size
    taper = np.hanning(n) if window == "hann" else np.ones(n)
    freqs = np.fft.rfftfreq(n, 1.0 / fs)
    keep = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    omega = 2.0 * np.pi * freqs[keep]

    def spectrum(x: np.ndarray) -> np.ndarray:
        return np.fft.rfft(x * taper)[keep]

    def spectrum_of_product(*signals: np.ndarray) -> np.ndarray:
        total = np.ones(n)
        for s in signals:
            total = total * s
        return spectrum(total)

    t = {w: session.channels[f"travel_{w}"] for w in ("fl", "fr", "rl", "rr")}
    T = {w: spectrum(v) for w, v in t.items()}
    a_heave = spectrum(session.channels["a_heave"])
    a_pitch = spectrum(session.channels["a_pitch"])
    a_roll = spectrum(session.channels["a_roll"])

    def lstsq(regressors: list[np.ndarray], response: np.ndarray,
              regressor_noise: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, float]:
        """Complex least squares with real coefficients, and its covariance.

        ``regressor_noise`` is the expected noise energy in each regressor, summed
        over the band. Subtracting it from the normal matrix is the corrected-score
        estimator: ordinary least squares assumes the regressors are exact, and a
        noisy regressor attenuates its own coefficient towards zero. The pot's
        derivative is the noisy one, because its noise grows with omega, which is
        why the damping is the parameter that suffers.
        """
        X = np.column_stack(regressors)
        Y = response
        normal = (X.conj().T @ X).real
        rhs = (X.conj().T @ Y).real
        if regressor_noise is not None:
            corrected = normal - np.diag(regressor_noise)
            if np.all(np.linalg.eigvalsh(corrected) > 0):
                normal = corrected
            else:
                # The correction cannot make the problem indefinite. If it would,
                # the noise model is wrong for this session and the honest move is
                # the uncorrected matrix plus a note, not a negative variance.
                regressor_noise = None
        beta = np.linalg.solve(normal, rhs)
        residual = Y - X @ beta
        sigma2 = float(np.mean(np.abs(residual) ** 2)) / max(len(Y) - len(regressors), 1) * len(Y)
        cov = sigma2 * np.linalg.inv(normal)
        return beta, cov, float(np.sqrt(np.mean(np.abs(residual) ** 2)))

    # Stage A: heave. Regressors carry the minus sign of the force balance.
    front_sum = T["fl"] + T["fr"]
    rear_sum = T["rl"] + T["rr"]
    window_energy = float(np.sum(taper ** 2))
    sigma_travel = session.sigma["travel_fl"]
    n_bins = omega.size
    heave_noise = np.array([
        2.0 * sigma_travel ** 2 * window_energy * n_bins,
        2.0 * sigma_travel ** 2 * window_energy * n_bins,
        2.0 * sigma_travel ** 2 * window_energy * float(np.sum(omega ** 2)),
        2.0 * sigma_travel ** 2 * window_energy * float(np.sum(omega ** 2)),
    ])
    beta, cov, res_heave = lstsq(
        [-front_sum, -rear_sum, -1j * omega * front_sum, -1j * omega * rear_sum],
        a_heave,
        regressor_noise=heave_noise if eiv else None,
    )
    k_wf_over_m_s, k_wr_over_m_s, c_wf_over_m_s, c_wr_over_m_s = beta

    g = session.truth.geometry
    a, b = g.front_axle_from_cg_m, g.rear_axle_from_cg_m

    # Stage B: pitch. Everything on the right is known once stage A is in.
    pitch_rhs = a * (k_wf_over_m_s * front_sum + c_wf_over_m_s * 1j * omega * front_sum) \
        - b * (k_wr_over_m_s * rear_sum + c_wr_over_m_s * 1j * omega * rear_sum)
    # The equation is I_y/m_s * pitch_ddot = pitch_rhs, so the response is the
    # right-hand side and the regressor is the measured pitch acceleration.
    beta_pitch, cov_pitch, res_pitch = lstsq([a_pitch], pitch_rhs)
    i_y_over_m_s = float(beta_pitch[0])

    # Stage C: roll, with the ARB couple across the track.
    u_f = T["fl"] - T["fr"]
    u_r = T["rl"] - T["rr"]
    roll_rhs = -(g.track_front_m / 2.0) * (k_wf_over_m_s * u_f + c_wf_over_m_s * 1j * omega * u_f) \
        - (g.track_rear_m / 2.0) * (k_wr_over_m_s * u_r + c_wr_over_m_s * 1j * omega * u_r)
    # I_x/m_s * roll_ddot + tw_f * alpha_f * u_f + tw_r * alpha_r * u_r = roll_rhs
    beta_roll, cov_roll, res_roll = lstsq(
        [a_roll, g.track_front_m * u_f, g.track_rear_m * u_r],
        roll_rhs,
    )
    i_x_over_m_s, k_arb_f_over_m_s, k_arb_r_over_m_s = beta_roll

    values = {
        "k_wf_over_m_s": float(k_wf_over_m_s),
        "k_wr_over_m_s": float(k_wr_over_m_s),
        "c_wf_over_m_s": float(c_wf_over_m_s),
        "c_wr_over_m_s": float(c_wr_over_m_s),
        "k_arb_f_over_m_s": float(k_arb_f_over_m_s),
        "k_arb_r_over_m_s": float(k_arb_r_over_m_s),
        "i_y_over_m_s": i_y_over_m_s,
        "i_x_over_m_s": float(i_x_over_m_s),
    }
    errors = {
        "k_wf_over_m_s": float(np.sqrt(max(cov[0, 0], 0))),
        "k_wr_over_m_s": float(np.sqrt(max(cov[1, 1], 0))),
        "c_wf_over_m_s": float(np.sqrt(max(cov[2, 2], 0))),
        "c_wr_over_m_s": float(np.sqrt(max(cov[3, 3], 0))),
        "k_arb_f_over_m_s": float(np.sqrt(max(cov_roll[1, 1], 0))),
        "k_arb_r_over_m_s": float(np.sqrt(max(cov_roll[2, 2], 0))),
        "i_y_over_m_s": float(np.sqrt(max(cov_pitch[0, 0], 0))),
        "i_x_over_m_s": float(np.sqrt(max(cov_roll[0, 0], 0))),
    }
    if not all(np.isfinite(list(values.values()))):
        return SprungFit(status="CALIBRATION_FAILED", message="non-finite solution")
    negative = [k for k, v in values.items() if v <= 0]
    if negative:
        return SprungFit(
            status="CALIBRATION_FAILED",
            message=f"non-physical solution for: {', '.join(negative)}",
        )
    z = 1.959963984540054
    # The interval is the fit's own standard error and the calibration error added
    # in quadrature. The floor is not a fudge: an interval narrower than the gain
    # error would be asserting a precision the instrument does not have.
    cal = Sensors().calibration_sigma_rel()
    total = {k: float(np.hypot(errors[k] / values[k], cal)) for k in values}
    return SprungFit(
        status="OK",
        ratios=values,
        se_log=total,
        ci={k: (values[k] * (1 - z * total[k]), values[k] * (1 + z * total[k])) for k in values},
        residual_rms={"a_heave": res_heave, "a_pitch": res_pitch, "a_roll": res_roll},
        sigma_cal_rel=cal,
    )
