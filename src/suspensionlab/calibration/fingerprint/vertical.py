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
    # accelerations come straight out of the state derivative
    C_acc = A[0:7, :]
    D_acc = B8[0:7, :]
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
    runs: tuple[Run, ...] = (
        Run(("FL", "FR"), 0.010, 0.300, 40.0),   # heave + pitch, small
        Run(("FL", "FR"), 0.020, 0.300, 50.0),   # heave + pitch, large
        Run(("FL",), 0.030, 0.250, 35.0),        # single wheel, front: roll + ARB split
        Run(("RL",), 0.030, 0.250, 35.0),        # single wheel, rear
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
    "REFUSALS",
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


@dataclass
class VerticalFit:
    status: str
    ratios: dict[str, float] = field(default_factory=dict)
    se_log: dict[str, float] = field(default_factory=dict)
    ci: dict[str, tuple[float, float]] = field(default_factory=dict)
    lack_of_fit_q: float = float("nan")
    lack_of_fit_threshold: float = float("nan")
    residual_rms_by_channel: dict[str, float] = field(default_factory=dict)
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "OK"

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
    channels: tuple[str, ...] = FIT_CHANNELS,
    max_nfev: int = 300,
) -> VerticalFit:
    """Fit the scale-free ratios of the 7-DOF vertical model to one session.

    Absolute mass is not fitted and not reported: the model is scale invariant, so
    the ratios are everything the data can support. A fit that leaves the
    physical box, or whose standard errors exceed 500%, is refused.
    """
    from scipy.optimize import least_squares

    dz_r = np.gradient(session.z_r, 1.0 / session.fs_hz, axis=1)
    x0 = np.log(start if start is not None else NOMINAL_RATIOS)

    def residual(x: np.ndarray) -> np.ndarray:
        ratios = np.exp(np.clip(x, -20.0, 20.0))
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
        wall = (np.maximum(0.0, _LOWER_LOG - x) + np.maximum(0.0, x - _UPPER_LOG)) / 0.01
        blocks.append(wall)
        return np.concatenate(blocks)

    fit = least_squares(residual, x0, method="lm", max_nfev=max_nfev)
    if not np.all(np.isfinite(fit.x)) or fit.status <= 0:
        return VerticalFit(status="CALIBRATION_FAILED", message=f"fit did not converge: {fit.message}")
    outside = [RATIOS[i] for i in range(len(RATIOS)) if not (_LOWER_LOG[i] <= fit.x[i] <= _UPPER_LOG[i])]
    if outside:
        return VerticalFit(status="CALIBRATION_FAILED", message=f"fit left the box for: {', '.join(outside)}")

    jac = fit.jac
    n_res = fit.fun.size
    dof = max(n_res - len(RATIOS), 1)
    s2 = float(2.0 * fit.cost / dof)
    try:
        cov = np.linalg.inv(jac.T @ jac)
    except np.linalg.LinAlgError:
        return VerticalFit(status="CALIBRATION_FAILED", message="singular normal matrix: ratios not separable")
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    if not np.all(np.isfinite(se)) or np.max(se) > 5.0:
        return VerticalFit(status="CALIBRATION_FAILED", message="ratios not separable: relative SE above 500%")

    z = 1.959963984540054
    ratios = np.exp(fit.x)
    result = VerticalFit(
        status="OK",
        ratios={n: float(ratios[i]) for i, n in enumerate(RATIOS)},
        se_log={n: float(se[i]) for i, n in enumerate(RATIOS)},
        ci={n: (float(np.exp(fit.x[i] - z * se[i])), float(np.exp(fit.x[i] + z * se[i])))
            for i, n in enumerate(RATIOS)},
        lack_of_fit_q=s2,
        lack_of_fit_threshold=1.0 + 4.0 * np.sqrt(2.0 / dof),
    )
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
        "absolute unsprung mass and absolute tyre rate",
        "Only the ratio k_t/m_u and the ratio m_u/m_s are observable from motion. With hub "
        "accelerometers the tyre-mode split is available as a ratio; the absolute value is "
        "not, because it is the same scale direction.",
        "Static unsprung weighing, or wheel-force transducers. Hub accelerometers alone "
        "give the ratio, not the value.",
        "needs_sensor",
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
