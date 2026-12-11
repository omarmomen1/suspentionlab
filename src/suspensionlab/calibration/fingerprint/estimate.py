"""The reference identifier: the simplest defensible estimator, and what it cannot see.

Design rule for this module: it is a *baseline*, not a product. It fits the
linear quarter car by weighted output-error least squares, and it reports
intervals from the linearised covariance, which is what almost every tool in
this space does. The harness exists to find out whether that is honest, so the
baseline must be the honest-to-a-fault version of ordinary practice, not a
straw man:

* parameters are fitted in log space, so the fit cannot walk through zero or
  negative mass and the interval is multiplicative, which is the right shape for
  a physical parameter;
* the residual is weighted by the sensor's own noise, not by a fitted scale, so
  a model that cannot explain the data cannot hide inside a larger sigma;
* a per-channel gain is estimated as a nuisance parameter. A calibrated sensor's
  sensitivity error is a few tenths of a percent, and on a wheel-acceleration
  channel of 100 m/s^2 that is still several standard deviations. Leaving it
  unmodelled makes every residual six times the sensor noise and makes the
  lack-of-fit test fire on correct models, which is the failure this harness
  exists to catch (see ``studies.falsification``);
* one absolute datum is supplied as a measurement (static corner mass from
  scales), not as a hard constraint, so its own error propagates;
* a fit that does not converge, or leaves the physical box, returns
  ``CALIBRATION_FAILED`` with no numbers.

Two covariance readings are reported from the same fit. ``known_sigma`` treats
the sensor noise as known from its datasheet; ``estimated_sigma`` inflates by
the observed residual scatter, which is the common default and which turns the
interval into a restatement of the fit rather than a statement about the world.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares

from suspensionlab.calibration.fingerprint.model import (
    PARAMETERS,
    QuarterCarTruth,
    channel_prediction,
    response_spectrum,
)
from suspensionlab.calibration.fingerprint.session import Session

#: Physical bounds the fit is not allowed outside. Wide enough not to bind on a
#: real car, narrow enough that a runaway fit is reported as a failure.
BOUNDS = {
    "m_s": (60.0, 900.0),
    "m_u": (8.0, 120.0),
    "k_w": (4_000.0, 150_000.0),
    "c_w": (200.0, 15_000.0),
    "k_t": (60_000.0, 900_000.0),
}

#: Nuisance channel gains: the factor by which each measured channel is off from
#: the model's own units. A sensor's calibration certificate is a measurement,
#: not a truth, and the fit has to carry its error.
NUISANCE = ("input_gain",)
GAIN_BOUNDS = (0.80, 1.25)

FIT_PARAMETERS = PARAMETERS + NUISANCE

#: Where a fit starts when the caller does not say. These are the app's own
#: quarter-car defaults, i.e. what a user who typed nothing would be fitting
#: from, so a failure to converge here is a real failure.
DEFAULT_START = QuarterCarTruth(
    m_s=300.0, m_u=35.0, k_w=25_000.0 * 0.85 ** 2,
    c_w=2_050.0 * 0.85 ** 2, k_t=200_000.0,
)

STATUS_OK = "OK"
STATUS_FAILED = "CALIBRATION_FAILED"

_LOWER = np.log(np.array([BOUNDS[n][0] for n in PARAMETERS] + [GAIN_BOUNDS[0]] * len(NUISANCE)))
_UPPER = np.log(np.array([BOUNDS[n][1] for n in PARAMETERS] + [GAIN_BOUNDS[1]] * len(NUISANCE)))


@dataclass
class IdentificationResult:
    """Everything the harness needs to judge one identification."""

    status: str
    parameters: dict[str, float] = field(default_factory=dict)
    se_log: dict[str, float] = field(default_factory=dict)
    ci_known: dict[str, tuple[float, float]] = field(default_factory=dict)
    ci_estimated: dict[str, tuple[float, float]] = field(default_factory=dict)
    correlation: dict[tuple[str, str], float] = field(default_factory=dict)
    condition_number: float = float("inf")
    s2: float = float("nan")
    lack_of_fit_q: float = float("nan")
    lack_of_fit_threshold: float = float("nan")
    residual_lag1: float = float("nan")
    residual_rms_by_channel: dict[str, float] = field(default_factory=dict)
    n_residuals: int = 0
    at_bound: list[str] = field(default_factory=list)
    anchor_used: bool = False
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK

    def relative_se(self, name: str) -> float:
        return self.se_log.get(name, float("nan"))

    def interval(self, name: str, mode: str = "known") -> tuple[float, float]:
        table = self.ci_known if mode == "known" else self.ci_estimated
        return table.get(name, (float("nan"), float("nan")))

    def covers(self, truth: QuarterCarTruth, mode: str = "known") -> dict[str, bool]:
        out = {}
        for name, value in zip(PARAMETERS, truth.as_array()):
            lo, hi = self.interval(name, mode)
            out[name] = bool(np.isfinite(lo) and lo <= value <= hi)
        return out


def _weighted_residual(
    x: np.ndarray,
    session: Session,
    dz_r: np.ndarray,
    anchor: tuple[float, float] | None,
    channels: tuple[str, ...] = ("a_s", "a_u", "x_susp"),
    with_gains: bool = True,
) -> np.ndarray:
    """Weighted residual at log parameters ``x``.

    The first five entries are log physical parameters; the next three, when
    present, are log channel gains. Exponentiating is clipped so a wild trial
    step cannot overflow the simulation, while the wall term below uses the
    unclipped value so the cost still punishes leaving the box.
    """
    x = np.asarray(x, dtype=float)
    physical = np.exp(np.clip(x[:5], -20.0, 20.0))
    # The road input's amplitude is never known to better than a percent, and a
    # percent of a 100 m/s^2 wheel-acceleration channel is tens of standard
    # deviations. It is estimated, not assumed, so its uncertainty lands in the
    # parameters instead of being hidden inside a larger sigma.
    gain = float(np.exp(np.clip(x[5], -1.0, 1.0))) if (with_gains and x.size > 5) else 1.0
    a_s, a_u, x_susp = channel_prediction(
        physical, session.z_r * gain, dz_r * gain, session.fs_hz
    )
    # The noise floor is the sensor's own noise plus its calibration error acting
    # on the signal it is measuring. A gain error is not white noise, but it is
    # an uncertainty the datasheet states, and leaving it out of the floor is
    # what makes a lack-of-fit test fire on a correct model.
    def floor(channel: str, measured: np.ndarray) -> np.ndarray:
        rel = session.sigma_rel.get(channel, 0.0) if session.sigma_rel else 0.0
        return np.sqrt(session.sigma[channel] ** 2 + (rel * np.abs(measured)) ** 2)

    blocks = {
        "a_s": (a_s - session.a_s) / floor("a_s", session.a_s),
        "a_u": (a_u - session.a_u) / floor("a_u", session.a_u),
        "x_susp": (x_susp - session.x_susp) / floor("x_susp", session.x_susp),
    }
    r = [blocks[c] for c in channels]
    if anchor is not None:
        mass, sigma_mass = anchor
        r.append(np.array([(np.exp(x[0]) + np.exp(x[1]) - mass) / sigma_mass]))
    wall = (np.maximum(0.0, _LOWER[: x.size] - x) + np.maximum(0.0, x - _UPPER[: x.size])) / 0.01
    r.append(wall)
    return np.concatenate(r)


def identify(
    session: Session,
    anchor_mass_kg: float | None = None,
    anchor_sigma_kg: float | None = None,
    start: QuarterCarTruth | None = None,
    max_nfev: int = 400,
    estimate_gains: bool = True,
) -> IdentificationResult:
    """Fit the linear quarter car to one session by output-error least squares.

    ``anchor_mass_kg`` is the static corner mass from scales. Without it the
    problem is rank deficient by one and the fit cannot separate scale from
    shape; the harness reports that as a failure rather than pretending to a
    number (see ``structural_identifiability``).
    """
    if not session.road_known or session.z_r is None:
        return IdentificationResult(
            status=STATUS_FAILED,
            message="no road input: a quarter car observed without its input has only "
            "mass-normalised ratios and an input spectrum to trade against them",
        )
    if anchor_mass_kg is not None and anchor_sigma_kg is None:
        anchor_sigma_kg = 0.02 * anchor_mass_kg
    anchor = (
        (float(anchor_mass_kg), float(anchor_sigma_kg))
        if anchor_mass_kg is not None
        else None
    )
    start = start or DEFAULT_START
    names = FIT_PARAMETERS if estimate_gains else PARAMETERS
    x0 = np.log(
        np.array(
            [getattr(start, n) for n in PARAMETERS] + ([1.0] * len(NUISANCE) if estimate_gains else []),
            dtype=float,
        )
    )
    lower = np.log(np.array([BOUNDS[n][0] for n in PARAMETERS] + ([GAIN_BOUNDS[0]] * len(NUISANCE) if estimate_gains else [])))
    upper = np.log(np.array([BOUNDS[n][1] for n in PARAMETERS] + ([GAIN_BOUNDS[1]] * len(NUISANCE) if estimate_gains else [])))
    dz_r = session.dz_r

    try:
        # Two stages. The wheel-acceleration channel carries a signal of about
        # 100 m/s^2 against 0.04 m/s^2 of noise, so its cost walls are tens of
        # thousands of standard deviations high: a single fit from the app's
        # defaults is a narrow curved valley and Levenberg-Marquardt leaves the
        # box on every seed. Suspension travel is the well-conditioned channel
        # (12 mm against 0.2 mm of noise) and identifies all five parameters on
        # its own, so it sets the start and the full residual refines it.
        stage1 = least_squares(
            _weighted_residual,
            x0[:5],
            args=(session, dz_r, anchor, ("x_susp",), False),
            method="lm",
            max_nfev=max_nfev,
        )
        start2 = np.concatenate([stage1.x, np.zeros(len(NUISANCE))]) if estimate_gains else stage1.x
        fit = least_squares(
            _weighted_residual,
            start2,
            args=(session, dz_r, anchor, ("a_s", "a_u", "x_susp"), estimate_gains),
            method="lm",
            max_nfev=max_nfev,
        )
    except (ValueError, FloatingPointError) as exc:  # a fit that cannot be run is not a number
        return IdentificationResult(status=STATUS_FAILED, message=f"fit raised: {exc}")

    if not np.all(np.isfinite(fit.x)) or not np.isfinite(fit.cost):
        return IdentificationResult(status=STATUS_FAILED, message="non-finite fit")
    if fit.status <= 0:
        return IdentificationResult(
            status=STATUS_FAILED, message=f"optimizer did not converge: {fit.message}"
        )

    theta = np.exp(fit.x)
    outside = [n for i, n in enumerate(names) if not (lower[i] <= fit.x[i] <= upper[i])]
    if outside:
        return IdentificationResult(
            status=STATUS_FAILED,
            message=f"fit left the physical bounds for: {', '.join(outside)}",
        )
    jac = fit.jac
    n_res = fit.fun.size
    dof = max(n_res - len(names), 1)
    s2 = float(2.0 * fit.cost / dof)

    try:
        cov_known = np.linalg.inv(jac.T @ jac)
    except np.linalg.LinAlgError:
        return IdentificationResult(
            status=STATUS_FAILED, message="singular normal matrix: parameters not separable"
        )
    cov_estimated = cov_known * s2
    se_known = np.sqrt(np.clip(np.diag(cov_known), 0.0, None))
    se_estimated = np.sqrt(np.clip(np.diag(cov_estimated), 0.0, None))

    if not np.all(np.isfinite(se_known)) or np.max(se_known) > 5.0:
        # A relative standard error over 500% is not an estimate of anything.
        return IdentificationResult(
            status=STATUS_FAILED,
            message="parameters not separable: relative standard error exceeds 500%",
            s2=s2,
        )

    z = 1.959963984540054
    result = IdentificationResult(
        status=STATUS_OK,
        parameters={n: float(theta[i]) for i, n in enumerate(names)},
        se_log={n: float(se_known[i]) for i, n in enumerate(names)},
        ci_known={
            n: (float(np.exp(fit.x[i] - z * se_known[i])), float(np.exp(fit.x[i] + z * se_known[i])))
            for i, n in enumerate(names)
        },
        ci_estimated={
            n: (
                float(np.exp(fit.x[i] - z * se_estimated[i])),
                float(np.exp(fit.x[i] + z * se_estimated[i])),
            )
            for i, n in enumerate(names)
        },
        condition_number=float(np.linalg.cond(jac)),
        s2=s2,
        n_residuals=int(n_res),
        anchor_used=anchor is not None,
    )

    corr = np.zeros((len(names), len(names)))
    for i in range(len(names)):
        for j in range(len(names)):
            corr[i, j] = cov_known[i, j] / np.sqrt(cov_known[i, i] * cov_known[j, j])
    for i, ni in enumerate(names):
        for j, nj in enumerate(names):
            if j > i:
                result.correlation[(ni, nj)] = float(corr[i, j])

    bounds_tol = 1e-6
    result.at_bound = [
        n for i, n in enumerate(names)
        if fit.x[i] - lower[i] < bounds_tol or upper[i] - fit.x[i] < bounds_tol
    ]

    # Lack of fit: with the noise known from the datasheet, Q is ~1 when the
    # model can explain the data and grows when it cannot. It is the only
    # honesty check that survives a wrong model, because interval width does
    # not: a wrong damper moves the estimate and keeps the interval tight.
    result.lack_of_fit_q = s2
    result.lack_of_fit_threshold = 1.0 + 4.0 * np.sqrt(2.0 / dof)
    normalised = fit.fun[: -len(names)]  # drop the wall rows
    if normalised.size > 2:
        result.residual_lag1 = float(np.corrcoef(normalised[:-1], normalised[1:])[0, 1])
    n = session.n_samples
    for channel, sl in (
        ("a_s", slice(0, n)),
        ("a_u", slice(n, 2 * n)),
        ("x_susp", slice(2 * n, 3 * n)),
    ):
        block = fit.fun[sl]
        result.residual_rms_by_channel[channel] = float(np.sqrt(np.mean(block ** 2)))
    return result


@dataclass
class Identifiability:
    """The singular-value view of what a session can and cannot determine."""

    singular_values: np.ndarray
    null_direction: np.ndarray
    parameter_names: tuple[str, ...]
    condition_number: float
    rank: int
    anchor_used: bool

    def describe(self) -> dict:
        return {
            "singular_values": [float(v) for v in self.singular_values],
            "condition_number": float(self.condition_number),
            "rank": int(self.rank),
            "null_direction": {
                n: float(self.null_direction[i]) for i, n in enumerate(self.parameter_names)
            },
            "anchor_used": self.anchor_used,
        }


def structural_identifiability(
    session: Session,
    anchor_mass_kg: float | None = None,
    anchor_sigma_kg: float | None = None,
    truth: QuarterCarTruth | None = None,
) -> Identifiability:
    """SVD of the weighted sensitivity matrix at the truth.

    The rank of this matrix is the number of parameter combinations the session
    actually measures. It is computed at the true parameters, so it is a
    statement about the experiment, not about an estimate.
    """
    truth = truth or session.truth
    anchor = None
    if anchor_mass_kg is not None:
        anchor_sigma_kg = anchor_sigma_kg or 0.02 * anchor_mass_kg
        anchor = (float(anchor_mass_kg), float(anchor_sigma_kg))
    x = np.log(np.append(truth.as_array(), np.ones(len(NUISANCE))))
    dz_r = session.dz_r

    # Central differences: the null direction is exact in the continuous model,
    # and a one-sided difference leaves enough truncation error to hide it.
    step = 1e-4
    cols = []
    for i in range(len(FIT_PARAMETERS)):
        xp, xm = x.copy(), x.copy()
        xp[i] += step
        xm[i] -= step
        cols.append(
            (
                _weighted_residual(xp, session, dz_r, anchor)
                - _weighted_residual(xm, session, dz_r, anchor)
            )
            / (2 * step)
        )
    jac = np.column_stack(cols)
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    scale = sv[0] if sv[0] > 0 else 1.0
    # A singular value below 1e-6 of the largest is a direction the session does
    # not measure: the parameter change it describes moves the signals by less
    # than a millionth of their own sensitivity.
    rank = int(np.sum(sv > 1e-6 * scale))
    return Identifiability(
        singular_values=sv,
        null_direction=vt[-1],
        parameter_names=FIT_PARAMETERS,
        condition_number=float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf"),
        rank=rank,
        anchor_used=anchor is not None,
    )


def unknown_input_identifiability(
    truth: QuarterCarTruth,
    frequencies_hz: np.ndarray | None = None,
) -> Identifiability:
    """What two motion channels can determine when the road is not measured.

    With an unknown input the only input-free quantity is the ratio of the two
    transfer functions, ``H_wheel / H_body``: the input spectrum cancels. That
    ratio is invariant to scaling every mass, stiffness and damping together, so
    at most four of the five parameters survive, and the fifth direction is the
    all-ones scale vector. This is the structural reason the identifier refuses a
    session with no measured road; the refusal is not a policy choice.
    """
    if frequencies_hz is None:
        frequencies_hz = np.logspace(np.log10(0.5), np.log10(40.0), 60)

    def ratio(log_theta: np.ndarray) -> np.ndarray:
        car = QuarterCarTruth(
            m_s=float(np.exp(log_theta[0])),
            m_u=float(np.exp(log_theta[1])),
            k_w=float(np.exp(log_theta[2])),
            c_w=float(np.exp(log_theta[3])),
            k_t=float(np.exp(log_theta[4])),
        )
        h = response_spectrum(car, frequencies_hz)
        r = h["a_u"] / h["a_s"]
        return np.concatenate([r.real, r.imag])

    x = np.log(truth.as_array())
    step = 1e-4
    cols = []
    for i in range(5):
        xp, xm = x.copy(), x.copy()
        xp[i] += step
        xm[i] -= step
        cols.append((ratio(xp) - ratio(xm)) / (2 * step))
    jac = np.column_stack(cols)
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    scale = sv[0] if sv[0] > 0 else 1.0
    rank = int(np.sum(sv > 1e-6 * scale))
    return Identifiability(
        singular_values=sv,
        null_direction=vt[-1],
        parameter_names=PARAMETERS,
        condition_number=float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf"),
        rank=rank,
        anchor_used=False,
    )


@dataclass
class CannotSee:
    """One thing the session cannot determine, and what would determine it."""

    parameter: str
    reason: str
    unlock: str
    kind: str  # "computed" | "structural" | "out_of_model"


#: Things no vertical quarter-car session can see, whatever the noise level.
STRUCTURAL_LIMITS: tuple[CannotSee, ...] = (
    CannotSee(
        "k_s and MR separately",
        "Only the wheel rate k_w = k_s * MR^2 enters a vertical response; a spring rate "
        "and a motion ratio that multiply to the same wheel rate are the same experiment.",
        "A kinematics sweep: measure wheel travel against spring or damper travel and fit "
        "the motion ratio, then k_s = k_w / MR^2.",
        "structural",
    ),
    CannotSee(
        "c and MR separately",
        "Same confound as the spring: only c_w = c * MR^2 is observable.",
        "The same kinematics sweep supplies MR, then c = c_w / MR^2.",
        "structural",
    ),
    CannotSee(
        "tyre damping c_t",
        "Tyre damping acts on the same tyre deflection as tyre stiffness and is two orders "
        "of magnitude smaller; at any realistic noise level it trades against k_t and the "
        "road-input error.",
        "A tyre test rig, or a cleat test with the tyre force measured directly.",
        "out_of_model",
    ),
    CannotSee(
        "bump-stop rate and gap",
        "They do not engage at the amplitudes this session uses, so the data contains no "
        "information about them.",
        "A kerb strike or a large cleat at increasing speed until the stop engages, plus "
        "the stop's own dimensions from the damper build sheet.",
        "out_of_model",
    ),
    CannotSee(
        "damper curve shape (digression, compression/rebound asymmetry)",
        "The reference model assumes one linear coefficient. A real damper is asymmetric "
        "and saturates, and a linear fit reports an average that is neither.",
        "A damper dyno sweep, or a bump and a pothole at the same speed to excite both "
        "directions with known input.",
        "out_of_model",
    ),
    CannotSee(
        "any lateral or longitudinal parameter (cornering stiffness, roll stiffness, "
        "anti-dive, differential behaviour)",
        "A quarter car has one vertical degree of freedom per corner and no tyre lateral "
        "model; no manoeuvre in this harness can excite them.",
        "Step steer, double lane change, braking in turn and a constant-radius skidpad, "
        "on a full-car model with a lateral tyre model. Out of scope until the quarter-car "
        "harness is honest.",
        "out_of_model",
    ),
)


def cannot_see(result: IdentificationResult, ident: Identifiability | None = None) -> list[CannotSee]:
    """Classify what this session did not determine, with the reason and the unlock."""
    out: list[CannotSee] = []
    if ident is not None and ident.rank < len(FIT_PARAMETERS):
        out.append(
            CannotSee(
                "absolute scale (any of m_s, m_u, k_w, c_w, k_t individually)",
                "The motion response of this model is invariant to scaling every mass, "
                "stiffness and damping by the same factor, so only ratios are observable. "
                f"The sensitivity matrix has rank {ident.rank} of {len(FIT_PARAMETERS)}.",
                "One absolute datum: static corner mass from scales (used here), or a "
                "measured force in the spring or tyre path.",
                "structural",
            )
        )
    if result.ok:
        for name in PARAMETERS:
            rel = result.relative_se(name)
            if rel > 0.5:
                out.append(
                    CannotSee(
                        name,
                        f"Relative standard error {100 * rel:.0f}%: the session bounds it "
                        "but does not determine it.",
                        "A second, different manoeuvre, or a direct measurement of that "
                        "component.",
                        "computed",
                    )
                )
        for (a, b), r in result.correlation.items():
            if abs(r) > 0.995 and a in PARAMETERS and b in PARAMETERS:
                out.append(
                    CannotSee(
                        f"{a} vs {b}",
                        f"Correlation {r:+.4f}: the session moves them together and cannot "
                        "separate them.",
                        "A manoeuvre that excites one without the other, or a measured "
                        "value for one of them.",
                        "computed",
                    )
                )
    out.extend(STRUCTURAL_LIMITS)
    return out


__all__ = [
    "BOUNDS",
    "DEFAULT_START",
    "FIT_PARAMETERS",
    "GAIN_BOUNDS",
    "NUISANCE",
    "STATUS_FAILED",
    "STATUS_OK",
    "CannotSee",
    "IdentificationResult",
    "Identifiability",
    "STRUCTURAL_LIMITS",
    "cannot_see",
    "identify",
    "structural_identifiability",
    "unknown_input_identifiability",
]
