"""Twin — fit the lap model to a customer's own logged lap, then predict a lap it has never seen.

Twin is the second flagship feature. Its promise is narrow and checkable:

1. Take one logged lap from the customer's car (time, speed, lateral g, and — when the log has
   them — the path's own x/y positions).
2. Fit a small, named set of model parameters to that lap.
3. Predict a *different* lap of the same track blind: geometry from that lap's path only, never
   its speed.
4. Report the error on the blind lap. That number, not the training residual, is the product.
5. Refuse to answer setup what-ifs when the blind error is larger than the refusal threshold, or
   when the parameter the customer asks about is one this lap cannot identify.

Design rules this module enforces, because a fitted model is exactly where a plausible number
turns into a false one:

- **The training residual is never presented as accuracy.** ``TwinFit.fit_rmse_ms`` is labelled
  "training" everywhere it appears; the headline is ``TwinFit.blind_error_s``.
- **Geometry never comes from speed when a path exists.** When a lap carries x/y, curvature is
  computed from the path and the lap's speed is used only to score the model. When no path
  exists, curvature has to be inferred from ``ay / v**2``, which is mildly circular; that lap is
  marked ``geometry_source="speed_latg"`` and the caveat travels with the result.
- **A parameter is only reported as identified when the lap actually constrains it.** Each
  candidate parameter gets its lap-time span over its plausible range and, when fitted, a
  standard error from the fit Jacobian. Anything the lap cannot see is listed as refused.
- **A claimed setup gain must clear the error the model demonstrated on the blind lap.** A
  predicted gain smaller than that error is reported as "inside the demonstrated error", not as
  a gain.
- Every result carries a ``run_hash`` over its inputs and a ``basis`` chip per parameter.

The module has no I/O and no framework imports: it takes arrays in and returns dataclasses that
serialise to plain dicts for the API layer.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from suspensionlab.physics.lap_sim import (
    LapSimVehicleParams,
    TrackSegment,
    simulate_lap,
)

MODEL_VERSION = "twin-lap-v1"

#: Blind-lap error above which Twin refuses every what-if. This is the published contract:
#: a model that misses a lap it never fitted by more than a second has not earned the right to
#: tell anyone which way to turn a damper.
BLIND_ERROR_REFUSAL_S = 1.0

#: A parameter must move lap time by at least this much over its plausible range to be callable
#: from a single lap. Below it, the lap does not constrain the parameter and Twin refuses it.
IDENTIFIABLE_MIN_SPAN_S = 0.05

#: Default set of parameters Twin fits. Each entry: (field, unit, lower, upper, label).
FIT_PARAMETERS: Tuple[Tuple[str, str, float, float, str], ...] = (
    ("mu_0", "-", 0.60, 1.80, "Peak friction (effective grip)"),
    ("cl_total", "-", 0.00, 3.00, "Downforce coefficient"),
    ("cd_total", "-", 0.20, 1.20, "Drag coefficient"),
)

#: Parameters a what-if may change. These are setup and aero-package choices; the fitted grip and
#: the declared mass are not setup changes and are refused as what-ifs.
SETUP_PARAMETERS: Tuple[str, ...] = (
    "k_arb_front_nm_rad",
    "k_arb_rear_nm_rad",
    "k_spring_front_n_m",
    "k_spring_rear_n_m",
    "aero_balance_front",
    "brake_bias_front",
    "static_rh_front_mm",
    "static_rh_rear_mm",
    "cl_total",
)

#: Parameters Twin always reports on, fitted or not, so the customer sees what the lap can and
#: cannot say. Each entry: (field, unit, span, label, reason_when_refused).
REPORTED_PARAMETERS: Tuple[Tuple[str, str, float, str, str], ...] = (
    ("mu_0", "-", 0.30, "Peak friction (effective grip)", ""),
    ("cl_total", "-", 0.60, "Downforce coefficient", ""),
    ("cd_total", "-", 0.20, "Drag coefficient", ""),
    ("brake_bias_front", "-", 0.10, "Front brake bias", "not separable from grip on a lap with no measured brake pressures"),
    ("aero_balance_front", "-", 0.10, "Aerodynamic balance", "needs a speed range wide enough to separate front and rear downforce"),
    ("k_arb_front_nm_rad", "N m/rad", 20000.0, "Front anti-roll bar rate", "lap time barely moves with bar rate at this tyre model"),
    ("k_spring_front_n_m", "N/m", 40000.0, "Front spring rate", "lap time barely moves with spring rate at this tyre model"),
    ("k_arb_rear_nm_rad", "N m/rad", 20000.0, "Rear anti-roll bar rate", "lap time barely moves with bar rate at this tyre model"),
    ("k_spring_rear_n_m", "N/m", 40000.0, "Rear spring rate", "lap time barely moves with spring rate at this tyre model"),
    ("static_rh_front_mm", "mm", 20.0, "Front ride height", "needs a measured aero map before ride height can be separated from downforce"),
    ("mass_kg", "kg", 120.0, "Mass", "declared from the setup sheet; a lap cannot weigh the car"),
)


# --------------------------------------------------------------------------------------
# Laps
# --------------------------------------------------------------------------------------


@dataclass
class TwinLap:
    """One logged lap, as channels sampled in time.

    ``x_m``/``y_m`` are optional. When present they are the track geometry of record and the
    lap's speed is used only for scoring. When absent, curvature falls back to ``ay / v**2``.
    """

    name: str
    time_s: np.ndarray
    speed_ms: np.ndarray
    lat_g: Optional[np.ndarray] = None
    x_m: Optional[np.ndarray] = None
    y_m: Optional[np.ndarray] = None
    z_m: Optional[np.ndarray] = None
    distance_m: Optional[np.ndarray] = None
    source: str = "unknown"

    def __post_init__(self) -> None:
        self.time_s = np.asarray(self.time_s, dtype=float)
        self.speed_ms = np.asarray(self.speed_ms, dtype=float)
        if self.lat_g is not None:
            self.lat_g = np.asarray(self.lat_g, dtype=float)
        if self.x_m is not None:
            self.x_m = np.asarray(self.x_m, dtype=float)
        if self.y_m is not None:
            self.y_m = np.asarray(self.y_m, dtype=float)
        if self.z_m is not None:
            self.z_m = np.asarray(self.z_m, dtype=float)
        if self.distance_m is not None:
            self.distance_m = np.asarray(self.distance_m, dtype=float)
        self._validate()

    def _validate(self) -> None:
        n = len(self.time_s)
        if n < 50:
            raise ValueError(
                f"Lap '{self.name}' has {n} samples; a lap needs at least 50 to define a track."
            )
        if len(self.speed_ms) != n:
            raise ValueError(f"Lap '{self.name}': speed has {len(self.speed_ms)} samples, time has {n}.")
        if np.any(np.diff(self.time_s) <= 0):
            raise ValueError(f"Lap '{self.name}': time is not strictly increasing.")
        if not np.all(np.isfinite(self.speed_ms)):
            raise ValueError(f"Lap '{self.name}': speed contains non-finite samples.")
        if self.lat_g is not None and len(self.lat_g) != n:
            raise ValueError(f"Lap '{self.name}': lateral g has {len(self.lat_g)} samples, time has {n}.")
        if (self.x_m is None) != (self.y_m is None):
            raise ValueError(f"Lap '{self.name}': x and y must be supplied together.")
        if self.x_m is not None and len(self.x_m) != n:
            raise ValueError(f"Lap '{self.name}': path has {len(self.x_m)} samples, time has {n}.")
        if self.z_m is not None and len(self.z_m) != n:
            raise ValueError(f"Lap '{self.name}': elevation has {len(self.z_m)} samples, time has {n}.")

    @property
    def lap_time_s(self) -> float:
        return float(self.time_s[-1] - self.time_s[0])

    @property
    def has_path(self) -> bool:
        return self.x_m is not None and self.y_m is not None

    @property
    def max_speed_ms(self) -> float:
        return float(np.max(self.speed_ms))

    @classmethod
    def from_channels(
        cls,
        name: str,
        time_s: Sequence[float],
        speed_ms: Sequence[float],
        lat_g: Optional[Sequence[float]] = None,
        x_m: Optional[Sequence[float]] = None,
        y_m: Optional[Sequence[float]] = None,
        z_m: Optional[Sequence[float]] = None,
        distance_m: Optional[Sequence[float]] = None,
        source: str = "unknown",
    ) -> "TwinLap":
        """Build a lap from plain sequences, shifting time to start at zero."""
        t = np.asarray(time_s, dtype=float)
        return cls(
            name=name,
            time_s=t - t[0],
            speed_ms=np.asarray(speed_ms, dtype=float),
            lat_g=None if lat_g is None else np.asarray(lat_g, dtype=float),
            x_m=None if x_m is None else np.asarray(x_m, dtype=float),
            y_m=None if y_m is None else np.asarray(y_m, dtype=float),
            z_m=None if z_m is None else np.asarray(z_m, dtype=float),
            distance_m=None if distance_m is None else np.asarray(distance_m, dtype=float),
            source=source,
        )

    def digest(self) -> str:
        """Stable hash of the channels, used in the run hash."""
        h = hashlib.sha256()
        h.update(self.name.encode())
        for arr in (self.time_s, self.speed_ms, self.lat_g, self.x_m, self.y_m, self.z_m):
            if arr is None:
                h.update(b"none")
            else:
                h.update(np.ascontiguousarray(arr, dtype=np.float64).tobytes())
        return h.hexdigest()


# --------------------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------------------


@dataclass
class TwinGeometry:
    """A track built from one lap, ready for the lap solver."""

    segments: List[TrackSegment]
    length_m: float
    n_points: int
    method: str  # "path" | "speed_latg"
    path_length_m: Optional[float] = None

    @property
    def distances(self) -> np.ndarray:
        return np.array([s.distance for s in self.segments], dtype=float)

    @property
    def curvatures(self) -> np.ndarray:
        return np.array([s.curvature for s in self.segments], dtype=float)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "length_m": round(self.length_m, 1),
            "n_points": self.n_points,
            "method": self.method,
            "path_length_m": None if self.path_length_m is None else round(self.path_length_m, 1),
        }


def _smooth(y: np.ndarray, window: int, poly: int = 2) -> np.ndarray:
    """Savitzky-Golay smoothing that degrades gracefully on short arrays."""
    from scipy.signal import savgol_filter

    n = len(y)
    w = int(min(window, n if n % 2 == 1 else n - 1))
    if w < 5:
        return y.copy()
    if w % 2 == 0:
        w -= 1
    p = min(poly, w - 2)
    return savgol_filter(y, w, p, mode="wrap")


def _geometry_from_path(
    x: np.ndarray, y: np.ndarray, n_points: int, z: Optional[np.ndarray] = None
) -> TwinGeometry:
    """Curvature from the logged path itself, resampled onto a uniform distance grid."""
    chord = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
    total = float(chord[-1])
    if total < 100.0:
        raise ValueError("Lap path is shorter than 100 m; cannot build a track from it.")

    s_u = np.linspace(0.0, total, n_points)
    x_u = np.interp(s_u, chord, x)
    y_u = np.interp(s_u, chord, y)

    # A logged lap rarely ends exactly where it began. Left alone, the closure gap becomes a
    # fake hairpin at the start/finish line and the solver brakes for it every lap. Spread the
    # gap along the lap, the same way the telemetry track parser does.
    gap = math.hypot(x_u[-1] - x_u[0], y_u[-1] - y_u[0])
    if gap > 2.0:
        frac = np.linspace(0.0, 1.0, n_points)
        x_u = x_u - frac * (x_u[-1] - x_u[0])
        y_u = y_u - frac * (y_u[-1] - y_u[0])

    ds = total / max(n_points - 1, 1)
    # Smooth the path over ~12 m before differentiating: GPS noise differentiated twice is noise.
    win = max(5, int(round(12.0 / max(ds, 0.5))) | 1)
    x_s = _smooth(x_u, win)
    y_s = _smooth(y_u, win)

    heading = np.unwrap(np.arctan2(np.gradient(y_s, ds), np.gradient(x_s, ds)))
    kappa = np.gradient(heading, ds)
    kappa = _smooth(kappa, max(5, int(round(20.0 / max(ds, 0.5))) | 1))

    # A GPS spike differentiated twice is not a corner. Roll off the extreme tail rather than
    # let one sample invent a 5 m-radius hairpin the driver never took.
    from scipy.signal import medfilt

    if n_points >= 11:
        kappa = medfilt(kappa, kernel_size=5)
    kappa = np.clip(kappa, -0.15, 0.15)

    # Elevation, when the log carries it: the grade changes the speed the car can hold and the
    # vertical curvature changes the load on the tyres.
    z_u = None
    grade = np.zeros(n_points)
    kappa_z = np.zeros(n_points)
    if z is not None:
        z_u = np.interp(s_u, chord, z)
        z_s = _smooth(z_u, max(5, int(round(30.0 / max(ds, 0.5))) | 1))
        grade = np.gradient(z_s, ds)
        kappa_z = _smooth(np.gradient(grade, ds), max(5, int(round(25.0 / max(ds, 0.5))) | 1))
        z_u = z_s

    segments = [
        TrackSegment(
            distance=float(s_u[i]),
            curvature=float(kappa[i]),
            elevation=float(z_u[i]) if z_u is not None else 0.0,
            bank_angle=0.0,
            sector=1 if s_u[i] < total / 3.0 else (2 if s_u[i] < 2.0 * total / 3.0 else 3),
            x_m=float(x_u[i]),
            y_m=float(y_u[i]),
            dz_ds=float(grade[i]),
            kappa_z=float(kappa_z[i]),
            elevation_source="logged" if z_u is not None else "none",
        )
        for i in range(n_points)
    ]
    return TwinGeometry(
        segments=segments, length_m=total, n_points=n_points, method="path", path_length_m=total
    )


def _geometry_from_speed_latg(lap: TwinLap, n_points: int) -> TwinGeometry:
    """Fallback geometry: curvature = ay / v^2, distance integrated from speed.

    This is mildly circular — the lap's own speed sets its curvature — and the result says so
    through ``method="speed_latg"``.
    """
    if lap.lat_g is None:
        raise ValueError(
            f"Lap '{lap.name}' has neither a path nor lateral g; Twin cannot build a track from it."
        )
    v = lap.speed_ms
    t = lap.time_s
    ds = np.maximum(0.5 * (v[1:] + v[:-1]), 0.2) * np.diff(t)
    dist = np.r_[0.0, np.cumsum(ds)]
    total = float(dist[-1])
    if total < 100.0:
        raise ValueError("Lap integrates to less than 100 m; cannot build a track from it.")

    ay = lap.lat_g * 9.81
    kappa_raw = ay / np.maximum(v ** 2, 16.0)
    s_u = np.linspace(0.0, total, n_points)
    kappa = np.interp(s_u, dist, kappa_raw)
    ds_u = total / max(n_points - 1, 1)
    kappa = _smooth(kappa, max(5, int(round(25.0 / max(ds_u, 0.5))) | 1))

    segments = [
        TrackSegment(
            distance=float(s_u[i]),
            curvature=float(kappa[i]),
            sector=1 if s_u[i] < total / 3.0 else (2 if s_u[i] < 2.0 * total / 3.0 else 3),
        )
        for i in range(n_points)
    ]
    return TwinGeometry(segments=segments, length_m=total, n_points=n_points, method="speed_latg")


def build_geometry(lap: TwinLap, n_points: int = 720) -> TwinGeometry:
    """Build the track of record for a lap: from its path when it has one, else from speed+lat g."""
    n_points = int(max(120, min(n_points, 4000)))
    if lap.has_path:
        return _geometry_from_path(lap.x_m, lap.y_m, n_points, z=lap.z_m)
    return _geometry_from_speed_latg(lap, n_points)


def measured_speed_on_geometry(lap: TwinLap, geometry: TwinGeometry) -> np.ndarray:
    """The lap's measured speed, resampled onto the geometry's distance grid.

    Normalised distance is used so a small difference between the logged distance and the
    reconstructed path length cannot stretch the trace.
    """
    if lap.distance_m is not None and len(lap.distance_m) == len(lap.speed_ms):
        d = lap.distance_m - lap.distance_m[0]
    elif lap.has_path:
        d = np.r_[0.0, np.cumsum(np.hypot(np.diff(lap.x_m), np.diff(lap.y_m)))]
    else:
        ds = np.maximum(0.5 * (lap.speed_ms[1:] + lap.speed_ms[:-1]), 0.2) * np.diff(lap.time_s)
        d = np.r_[0.0, np.cumsum(ds)]
    if d[-1] <= 0:
        raise ValueError(f"Lap '{lap.name}' has zero travelled distance.")
    frac = d / d[-1]
    return np.interp(np.linspace(0.0, 1.0, geometry.n_points), frac, lap.speed_ms)


# --------------------------------------------------------------------------------------
# Vehicle parameters
# --------------------------------------------------------------------------------------


def declared_vehicle_params(**overrides: Any) -> LapSimVehicleParams:
    """A plain ``LapSimVehicleParams`` with the solver's class defaults, then the overrides.

    ``LapSimVehicleParams.__init__`` ignores keyword arguments, so overrides are applied as
    attributes here; every field name used by the fit is a real attribute of that class.
    """
    vp = LapSimVehicleParams()
    for key, value in overrides.items():
        if not hasattr(vp, key):
            raise AttributeError(f"LapSimVehicleParams has no field '{key}'")
        setattr(vp, key, value)
    return vp


def _params_with(base: LapSimVehicleParams, **changes: float) -> LapSimVehicleParams:
    vp = copy.copy(base)
    for key, value in changes.items():
        setattr(vp, key, float(value))
    return vp


# --------------------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------------------


@dataclass
class TwinParameter:
    """One model parameter and what the lap could say about it."""

    name: str
    label: str
    unit: str
    declared: float
    fitted: Optional[float]
    lower: Optional[float]
    upper: Optional[float]
    fitted_flag: bool
    identified: bool
    lap_time_span_s: Optional[float]
    standard_error: Optional[float]
    reason: str = ""

    @property
    def basis(self) -> str:
        if self.fitted_flag and self.identified:
            return "fitted"
        if self.fitted_flag:
            return "fitted (weak)"
        return "declared"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "unit": self.unit,
            "declared": _round(self.declared, 4),
            "fitted": None if self.fitted is None else _round(self.fitted, 4),
            "lower": None if self.lower is None else _round(self.lower, 4),
            "upper": None if self.upper is None else _round(self.upper, 4),
            "fitted_flag": self.fitted_flag,
            "identified": self.identified,
            "lap_time_span_s": None if self.lap_time_span_s is None else _round(self.lap_time_span_s, 4),
            "standard_error": None if self.standard_error is None else _round(self.standard_error, 4),
            "basis": self.basis,
            "reason": self.reason,
        }


@dataclass
class TwinRefusal:
    """A refusal is a real output, not an error: it names what Twin will not answer and why."""

    code: str
    message: str
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"code": self.code, "message": self.message, "evidence": self.evidence}


@dataclass
class TwinPrediction:
    """The model's lap on a given geometry, scored against that lap's measured speed."""

    lap_name: str
    lap_time_s: float
    measured_lap_time_s: float
    error_s: float
    trace_rmse_ms: float
    converged: Optional[bool]
    entry_speed_ms: float
    warnings: List[str]
    geometry: Dict[str, Any]
    speeds_ms: List[float]
    measured_speeds_ms: List[float]
    distances_m: List[float]

    def to_dict(self, with_trace: bool = True) -> Dict[str, Any]:
        out = {
            "lap_name": self.lap_name,
            "lap_time_s": _round(self.lap_time_s, 3),
            "measured_lap_time_s": _round(self.measured_lap_time_s, 3),
            "error_s": _round(self.error_s, 3),
            "trace_rmse_ms": _round(self.trace_rmse_ms, 3),
            "converged": self.converged,
            "entry_speed_ms": _round(self.entry_speed_ms, 3),
            "warnings": self.warnings,
            "geometry": self.geometry,
        }
        if with_trace:
            out["distances_m"] = [_round(v, 2) for v in self.distances_m]
            out["speeds_ms"] = [_round(v, 3) for v in self.speeds_ms]
            out["measured_speeds_ms"] = [_round(v, 3) for v in self.measured_speeds_ms]
        return out


@dataclass
class TwinWhatIf:
    """A setup change evaluated against the fitted car, with its verdict."""

    changes: Dict[str, float]
    base_lap_time_s: float
    changed_lap_time_s: float
    delta_s: float
    band_s: float
    verdict: str  # "claim" | "inside_error" | "refused"
    refusal: Optional[TwinRefusal]
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "changes": {k: _round(v, 5) for k, v in self.changes.items()},
            "base_lap_time_s": _round(self.base_lap_time_s, 3),
            "changed_lap_time_s": _round(self.changed_lap_time_s, 3),
            "delta_s": _round(self.delta_s, 3),
            "band_s": _round(self.band_s, 3),
            "verdict": self.verdict,
            "refusal": None if self.refusal is None else self.refusal.to_dict(),
            "notes": self.notes,
        }


@dataclass
class TwinFit:
    """The fitted car plus the blind evidence that decides whether Twin may speak."""

    reference_lap: TwinLap
    blind_lap: TwinLap
    parameters: List[TwinParameter]
    fitted_params: LapSimVehicleParams
    declared_params: LapSimVehicleParams
    reference_prediction: TwinPrediction
    blind_prediction: TwinPrediction
    baseline_prediction: TwinPrediction
    geometry_reference: TwinGeometry
    geometry_blind: TwinGeometry
    fit_rmse_ms: float
    n_evaluations: int
    converged: bool
    run_hash: str
    refusal: Optional[TwinRefusal]
    warnings: List[str] = field(default_factory=list)
    dropped_parameters: List[str] = field(default_factory=list)

    # -- derived headline numbers -------------------------------------------------------

    @property
    def baseline_error_s(self) -> float:
        """Blind-lap error with the declared (unfitted) car."""
        return self.baseline_prediction.error_s

    @property
    def blind_error_s(self) -> float:
        """Blind-lap error with the fitted car. This is Twin's accuracy claim."""
        return self.blind_prediction.error_s

    @property
    def blind_error_abs_s(self) -> float:
        return abs(self.blind_error_s)

    @property
    def driver_spread_s(self) -> float:
        """How far apart the two logged laps were, before the model says anything.

        This is the yardstick a blind error has to be read against: no car model can predict a
        driver's lap-to-lap variation, so an error close to the spread means the model is as
        accurate as the data is repeatable.
        """
        return float(self.blind_lap.lap_time_s - self.reference_lap.lap_time_s)

    @property
    def may_answer_what_ifs(self) -> bool:
        return self.refusal is None

    def parameter(self, name: str) -> Optional[TwinParameter]:
        for p in self.parameters:
            if p.name == name:
                return p
        return None

    def what_if(
        self,
        changes: Dict[str, float],
        *,
        lap: Optional[TwinLap] = None,
        geometry: Optional[TwinGeometry] = None,
    ) -> TwinWhatIf:
        """Evaluate a setup change on the fitted car over the blind lap's track.

        Refused when the blind error is above the published threshold, or when any changed
        parameter is one this lap cannot identify.
        """
        if self.refusal is not None:
            return TwinWhatIf(
                changes=dict(changes),
                base_lap_time_s=self.blind_prediction.lap_time_s,
                changed_lap_time_s=float("nan"),
                delta_s=float("nan"),
                band_s=BLIND_ERROR_REFUSAL_S,
                verdict="refused",
                refusal=self.refusal,
            )

        not_setup = [k for k in changes if k not in SETUP_PARAMETERS]
        if not_setup:
            return TwinWhatIf(
                changes=dict(changes),
                base_lap_time_s=self.blind_prediction.lap_time_s,
                changed_lap_time_s=float("nan"),
                delta_s=float("nan"),
                band_s=self.blind_error_abs_s,
                verdict="refused",
                refusal=TwinRefusal(
                    code="not_a_setup_change",
                    message=(
                        "Twin only answers what-ifs about setup: "
                        + ", ".join(sorted(SETUP_PARAMETERS))
                        + "."
                    ),
                    evidence={"rejected": sorted(not_setup)},
                ),
            )

        unknown = [k for k in changes if self.parameter(k) is None]
        if unknown:
            return TwinWhatIf(
                changes=dict(changes),
                base_lap_time_s=self.blind_prediction.lap_time_s,
                changed_lap_time_s=float("nan"),
                delta_s=float("nan"),
                band_s=self.blind_error_abs_s,
                verdict="refused",
                refusal=TwinRefusal(
                    code="unknown_parameter",
                    message=f"Twin does not model {', '.join(sorted(unknown))}.",
                    evidence={"unknown": sorted(unknown)},
                ),
            )

        blind = lap or self.blind_lap
        geom = geometry or self.geometry_blind
        not_identified = [k for k in changes if not (self.parameter(k) or TwinParameter("", "", "", 0, None, None, None, False, False, None, None)).identified]
        if not_identified:
            reasons = {
                k: (self.parameter(k).reason if self.parameter(k) else "") for k in not_identified
            }
            return TwinWhatIf(
                changes=dict(changes),
                base_lap_time_s=self.blind_prediction.lap_time_s,
                changed_lap_time_s=float("nan"),
                delta_s=float("nan"),
                band_s=self.blind_error_abs_s,
                verdict="refused",
                refusal=TwinRefusal(
                    code="parameter_not_identified",
                    message=(
                        "This lap does not constrain "
                        + ", ".join(sorted(not_identified))
                        + "; Twin will not predict a change it cannot see."
                    ),
                    evidence={"parameters": reasons},
                ),
            )

        changed = _params_with(self.fitted_params, **changes)
        sim = _simulate(changed, geom, v_start=self.blind_prediction.entry_speed_ms)
        base_time = self.blind_prediction.lap_time_s
        delta = sim["lap_time_s"] - base_time
        band = max(self.blind_error_abs_s, 0.01)
        if abs(delta) <= band:
            verdict = "inside_error"
            note = (
                f"Predicted change {delta:+.3f} s is inside the {band:.3f} s the model missed the "
                "blind lap by; Twin does not claim this as a gain."
            )
        elif abs(delta) <= 2.0 * band:
            verdict = "marginal"
            note = (
                f"Predicted change {delta:+.3f} s is bigger than the {band:.3f} s blind-lap error "
                "but less than twice it; treat the sign as the claim, not the size."
            )
        else:
            verdict = "claim"
            note = (
                f"Predicted change {delta:+.3f} s is more than twice the {band:.3f} s blind-lap error."
            )
        return TwinWhatIf(
            changes=dict(changes),
            base_lap_time_s=base_time,
            changed_lap_time_s=sim["lap_time_s"],
            delta_s=delta,
            band_s=band,
            verdict=verdict,
            refusal=None,
            notes=[note, *sim["warnings"]],
        )

    def to_dict(self, with_trace: bool = False) -> Dict[str, Any]:
        return {
            "model_version": MODEL_VERSION,
            "run_hash": self.run_hash,
            "reference_lap": {
                "name": self.reference_lap.name,
                "lap_time_s": _round(self.reference_lap.lap_time_s, 3),
                "source": self.reference_lap.source,
            },
            "blind_lap": {
                "name": self.blind_lap.name,
                "lap_time_s": _round(self.blind_lap.lap_time_s, 3),
                "source": self.blind_lap.source,
            },
            "geometry": {
                "reference": self.geometry_reference.to_dict(),
                "blind": self.geometry_blind.to_dict(),
            },
            "fit": {
                "rmse_ms": _round(self.fit_rmse_ms, 3),
                "n_evaluations": self.n_evaluations,
                "converged": self.converged,
                "label": "training residual on the reference lap — not an accuracy claim",
            },
            "blind": {
                "baseline_error_s": _round(self.baseline_error_s, 3),
                "fitted_error_s": _round(self.blind_error_s, 3),
                "fitted_rmse_ms": _round(self.blind_prediction.trace_rmse_ms, 3),
                "improvement_s": _round(abs(self.baseline_error_s) - abs(self.blind_error_s), 3),
                "threshold_s": BLIND_ERROR_REFUSAL_S,
                "driver_spread_s": _round(self.driver_spread_s, 3),
            },
            "reference_prediction": self.reference_prediction.to_dict(with_trace),
            "blind_prediction": self.blind_prediction.to_dict(with_trace),
            "baseline_prediction": self.baseline_prediction.to_dict(with_trace),
            "parameters": [p.to_dict() for p in self.parameters],
            "dropped_parameters": self.dropped_parameters,
            "refusal": None if self.refusal is None else self.refusal.to_dict(),
            "may_answer_what_ifs": self.may_answer_what_ifs,
            "warnings": self.warnings,
        }


# --------------------------------------------------------------------------------------
# Solver bridge
# --------------------------------------------------------------------------------------


def _simulate(
    params: LapSimVehicleParams, geometry: TwinGeometry, v_start: Optional[float] = None
) -> Dict[str, Any]:
    """Run the quasi-steady lap solver on a fixed geometry.

    ``v_start`` is the lap's *measured* entry speed. A logged lap is an open run from a known
    speed, so the solver is told that speed instead of being asked to close a loop through a
    start point that, on a lap reconstructed from a real log, can sit mid-corner. This is
    measured data, not a fitted quantity.
    """
    res = simulate_lap(
        vehicle=params,
        track=geometry.segments,
        is_closed=v_start is None,
        v_start=v_start,
        compute_surface=False,
    )
    speeds = np.asarray(res.speeds, dtype=float)
    if len(speeds) != geometry.n_points:
        # The solver reports one speed per segment; anything else is a bug, not a rounding issue.
        raise RuntimeError(
            f"lap solver returned {len(speeds)} speeds for {geometry.n_points} segments"
        )
    return {
        "lap_time_s": float(res.lap_time_s),
        "speeds_ms": speeds,
        "converged": getattr(res, "solver_converged", True),
        "warnings": list(getattr(res, "solver_warnings", []) or []),
    }


def _prediction(
    params: LapSimVehicleParams, lap: TwinLap, geometry: TwinGeometry, measured_speed: np.ndarray
) -> TwinPrediction:
    v_start = float(measured_speed[0])
    sim = _simulate(params, geometry, v_start=v_start)
    speeds = sim["speeds_ms"]
    rmse = float(np.sqrt(np.mean((speeds - measured_speed) ** 2)))
    return TwinPrediction(
        lap_name=lap.name,
        lap_time_s=sim["lap_time_s"],
        measured_lap_time_s=lap.lap_time_s,
        error_s=sim["lap_time_s"] - lap.lap_time_s,
        trace_rmse_ms=rmse,
        converged=sim["converged"],
        entry_speed_ms=v_start,
        warnings=[w for w in sim["warnings"] if "no cyclic closure is required" not in w],
        geometry=geometry.to_dict(),
        speeds_ms=speeds.tolist(),
        measured_speeds_ms=np.asarray(measured_speed, dtype=float).tolist(),
        distances_m=geometry.distances.tolist(),
    )


# --------------------------------------------------------------------------------------
# Fitting
# --------------------------------------------------------------------------------------


def _fit_specs(names: Iterable[str]) -> List[Tuple[str, str, float, float, str]]:
    by_name = {spec[0]: spec for spec in FIT_PARAMETERS}
    specs: List[Tuple[str, str, float, float, str]] = []
    for name in names:
        if name not in by_name:
            raise ValueError(
                f"'{name}' is not a fittable Twin parameter. Fittable: {sorted(by_name)}"
            )
        specs.append(by_name[name])
    return specs


def _residual_vector(
    values: Sequence[float],
    specs: Sequence[Tuple[str, str, float, float, str]],
    base: LapSimVehicleParams,
    geometry: TwinGeometry,
    measured_speed: np.ndarray,
    measured_lap_time_s: float,
    v_start: float,
) -> np.ndarray:
    params = _params_with(base, **{spec[0]: v for spec, v in zip(specs, values)})
    sim = _simulate(params, geometry, v_start=v_start)
    speeds = sim["speeds_ms"]
    # Relative speed residual: a 1 m/s miss at 20 m/s and at 60 m/s are different mistakes.
    rel = (speeds - measured_speed) / np.maximum(measured_speed, 5.0)
    time_term = np.array([3.0 * (sim["lap_time_s"] - measured_lap_time_s)])
    return np.concatenate([rel, time_term])


def fit_twin(
    reference_lap: TwinLap,
    blind_lap: TwinLap,
    declared: Optional[LapSimVehicleParams] = None,
    *,
    fit_parameters: Sequence[str] = ("mu_0",),
    n_points: int = 720,
    max_nfev: int = 60,
) -> TwinFit:
    """Fit the model to ``reference_lap`` and score it on ``blind_lap``.

    Only parameters the reference lap can actually constrain are fitted. A requested parameter
    whose plausible range moves lap time by less than ``IDENTIFIABLE_MIN_SPAN_S`` is left at its
    declared value and reported as dropped, so the fit never spends freedom the lap cannot pay
    for. The blind lap's geometry is built from its own path (or, without a path, its speed and
    lateral g) and its speed is used only to score the prediction.
    """
    from scipy.optimize import least_squares

    declared = declared if declared is not None else declared_vehicle_params()
    requested = _fit_specs(fit_parameters)

    geom_ref = build_geometry(reference_lap, n_points=n_points)
    geom_blind = build_geometry(blind_lap, n_points=n_points)
    meas_ref = measured_speed_on_geometry(reference_lap, geom_ref)
    meas_blind = measured_speed_on_geometry(blind_lap, geom_blind)
    v_start_ref = float(meas_ref[0])

    warnings: List[str] = []
    if geom_ref.method == "speed_latg":
        warnings.append(
            "Reference lap has no path: its curvature was inferred from speed and lateral g, "
            "so the fit is mildly self-referential. A GPS or position log removes this."
        )
    if geom_blind.method == "speed_latg":
        warnings.append(
            "Blind lap has no path: its curvature was inferred from speed and lateral g."
        )

    spans_by_name = {name: span for name, _unit, span, _label, _reason in REPORTED_PARAMETERS}

    # Pre-check on the reference lap: drop anything the lap cannot see before spending fit
    # freedom on it. Two simulations per candidate, on the track the fit will actually use.
    dropped: List[str] = []
    specs: List[Tuple[str, str, float, float, str]] = []
    for spec in requested:
        name, span = spec[0], spans_by_name.get(spec[0], 0.0)
        base_time = _simulate(declared, geom_ref, v_start=v_start_ref)["lap_time_s"]
        lo = max(float(getattr(declared, name)) - span / 2.0, 1e-6)
        hi = float(getattr(declared, name)) + span / 2.0
        t_lo = _simulate(_params_with(declared, **{name: lo}), geom_ref, v_start=v_start_ref)["lap_time_s"]
        t_hi = _simulate(_params_with(declared, **{name: hi}), geom_ref, v_start=v_start_ref)["lap_time_s"]
        if abs(t_hi - t_lo) < IDENTIFIABLE_MIN_SPAN_S:
            dropped.append(name)
        else:
            specs.append(spec)
    if dropped:
        warnings.append(
            "Not fitted because the reference lap does not constrain them: "
            + ", ".join(dropped)
            + "."
        )

    x0 = np.array([float(getattr(declared, spec[0])) for spec in specs])
    lower = np.array([spec[2] for spec in specs])
    upper = np.array([spec[3] for spec in specs])
    x0 = np.clip(x0, lower + 1e-9, upper - 1e-9)

    n_evals = {"count": 0}

    def fun(x: np.ndarray) -> np.ndarray:
        n_evals["count"] += 1
        return _residual_vector(
            x, specs, declared, geom_ref, meas_ref, reference_lap.lap_time_s, v_start_ref
        )

    if specs:
        result = least_squares(
            fun,
            x0,
            bounds=(lower, upper),
            method="trf",
            x_scale="jac",
            max_nfev=max_nfev,
            xtol=1e-4,
            ftol=1e-4,
            gtol=1e-4,
        )
        fitted = _params_with(declared, **{spec[0]: float(v) for spec, v in zip(specs, result.x)})
        fit_ok = bool(result.success)
        jac = result.jac
        cost = result.cost
        n_resid = len(result.fun)
    else:
        # Nothing was identifiable: the declared car is the fitted car, and that is reported.
        fitted = declared
        fit_ok = True
        jac = np.zeros((1, 0))
        cost = 0.0
        n_resid = 1
        warnings.append("No requested parameter was identifiable from this lap; the declared car was used unchanged.")

    ref_sim = _simulate(fitted, geom_ref, v_start=v_start_ref)
    fit_rmse_ms = float(np.sqrt(np.mean((ref_sim["speeds_ms"] - meas_ref) ** 2)))

    # Parameter standard errors from the fit Jacobian: sigma^2 = 2*cost/(m-n) * (J^T J)^-1.
    #
    # The trace residuals are not independent samples: neighbouring points on one lap are the
    # same corner. Taken at face value the covariance is wildly optimistic (a standard error of
    # 0.001 on grip). It is inflated by the residual's own autocorrelation length so the number
    # is an honest order of magnitude rather than a fiction of sample count.
    std_errors: Dict[str, float] = {}
    if specs:
        try:
            dof = max(n_resid - len(specs), 1)
            resid = ref_sim["speeds_ms"] - meas_ref
            n_eff = _effective_sample_size(resid)
            s2 = 2.0 * cost / dof * (len(resid) / max(n_eff, 5.0))
            cov = np.linalg.pinv(jac.T @ jac) * s2
            for i, spec in enumerate(specs):
                std_errors[spec[0]] = float(math.sqrt(max(cov[i, i], 0.0)))
        except Exception:  # pragma: no cover - a singular Jacobian is reported as no estimate
            std_errors = {}

    # Identifiability: how far lap time moves across each parameter's plausible range, measured on
    # the blind lap's track so the answer is about the customer's circuit, not ours.
    span_cache: Dict[str, float] = {}

    def lap_time_span(name: str, span: float) -> float:
        if name in span_cache:
            return span_cache[name]
        lo = max(float(getattr(fitted, name)) - span / 2.0, 1e-6)
        hi = float(getattr(fitted, name)) + span / 2.0
        v0 = float(meas_blind[0])
        t_lo = _simulate(_params_with(fitted, **{name: lo}), geom_blind, v_start=v0)["lap_time_s"]
        t_hi = _simulate(_params_with(fitted, **{name: hi}), geom_blind, v_start=v0)["lap_time_s"]
        span_cache[name] = abs(t_hi - t_lo)
        return span_cache[name]

    fitted_names = {spec[0] for spec in specs}
    at_bound: Dict[str, bool] = {}
    for spec in specs:
        value = float(getattr(fitted, spec[0]))
        width = spec[3] - spec[2]
        at_bound[spec[0]] = bool(
            width > 0 and (abs(value - spec[2]) <= 0.01 * width or abs(value - spec[3]) <= 0.01 * width)
        )

    parameters: List[TwinParameter] = []
    for name, unit, span, label, refused_reason in REPORTED_PARAMETERS:
        declared_value = float(getattr(declared, name))
        fitted_value = float(getattr(fitted, name)) if name in fitted_names else None
        span_s = float(lap_time_span(name, span))
        if name in fitted_names:
            spec = next(s for s in specs if s[0] == name)
            lower_v, upper_v = spec[2], spec[3]
            se = std_errors.get(name)
            identifiable = span_s >= IDENTIFIABLE_MIN_SPAN_S and not at_bound.get(name, False)
            if se is not None and (upper_v - lower_v) > 0:
                identifiable = identifiable and (se < 0.5 * (upper_v - lower_v))
            if at_bound.get(name):
                reason = "the fit ran to its bound, so this lap cannot separate it from the model's structural error"
            elif se is not None and se >= 0.5 * (upper_v - lower_v):
                reason = "the fit's own uncertainty on this parameter is wider than its plausible range"
            else:
                reason = "" if identifiable else "the lap does not constrain this parameter tightly enough"
        elif name in dropped:
            lower_v, upper_v = None, None
            se = None
            identifiable = False
            reason = "dropped before fitting: the reference lap does not constrain it"
        else:
            lower_v, upper_v = None, None
            se = None
            identifiable = span_s >= IDENTIFIABLE_MIN_SPAN_S
            reason = "" if identifiable else refused_reason
        parameters.append(
            TwinParameter(
                name=name,
                label=label,
                unit=unit,
                declared=declared_value,
                fitted=fitted_value,
                lower=lower_v,
                upper=upper_v,
                fitted_flag=name in fitted_names,
                identified=bool(identifiable),
                lap_time_span_s=span_s,
                standard_error=se,
                reason=reason,
            )
        )

    reference_prediction = _prediction(fitted, reference_lap, geom_ref, meas_ref)
    blind_prediction = _prediction(fitted, blind_lap, geom_blind, meas_blind)
    baseline_prediction = _prediction(declared, blind_lap, geom_blind, meas_blind)

    driver_spread_s = float(blind_lap.lap_time_s - reference_lap.lap_time_s)

    refusal: Optional[TwinRefusal] = None
    if abs(blind_prediction.error_s) > BLIND_ERROR_REFUSAL_S:
        refusal = TwinRefusal(
            code="blind_error_above_threshold",
            message=(
                f"Twin missed the blind lap by {blind_prediction.error_s:+.3f} s, over the "
                f"{BLIND_ERROR_REFUSAL_S:.1f} s limit. It will not answer setup what-ifs for this car."
            ),
            evidence={
                "blind_error_s": _round(blind_prediction.error_s, 3),
                "threshold_s": BLIND_ERROR_REFUSAL_S,
                "baseline_error_s": _round(baseline_prediction.error_s, 3),
                "driver_spread_s": _round(driver_spread_s, 3),
            },
        )

    run_hash = hashlib.sha256(
        json.dumps(
            {
                "model": MODEL_VERSION,
                "reference": reference_lap.digest(),
                "blind": blind_lap.digest(),
                "declared": {spec[0]: float(getattr(declared, spec[0])) for spec in REPORTED_PARAMETERS},
                "fit": list(fit_parameters),
                "n_points": n_points,
                "fitted": {spec[0]: float(getattr(fitted, spec[0])) for spec in specs},
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()[:32]

    return TwinFit(
        reference_lap=reference_lap,
        blind_lap=blind_lap,
        parameters=parameters,
        fitted_params=fitted,
        declared_params=declared,
        reference_prediction=reference_prediction,
        blind_prediction=blind_prediction,
        baseline_prediction=baseline_prediction,
        geometry_reference=geom_ref,
        geometry_blind=geom_blind,
        fit_rmse_ms=fit_rmse_ms,
        n_evaluations=n_evals["count"],
        converged=fit_ok,
        run_hash=run_hash,
        refusal=refusal,
        warnings=warnings,
        dropped_parameters=dropped,
    )


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------


def _effective_sample_size(residual: np.ndarray, max_lag: int = 60) -> float:
    """Effective number of independent samples in a correlated residual series."""
    r = np.asarray(residual, dtype=float)
    r = r - np.mean(r)
    denom = float(np.dot(r, r))
    if denom <= 0.0 or len(r) < 10:
        return float(len(r))
    total = 0.0
    for lag in range(1, min(max_lag, len(r) - 1) + 1):
        rho = float(np.dot(r[:-lag], r[lag:]) / denom)
        if rho <= 0.0:
            break
        total += rho
    factor = 1.0 + 2.0 * total
    return float(max(len(r) / max(factor, 1.0), 5.0))


def _round(value: Optional[float], digits: int) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return round(float(value), digits)


def summarise(fit: TwinFit) -> str:
    """One-paragraph plain-language summary, used by the API and by tests."""
    lines = [
        f"Reference lap {fit.reference_lap.name}: {fit.reference_lap.lap_time_s:.3f} s "
        f"(fit residual {fit.fit_rmse_ms:.2f} m/s RMSE, training only).",
        f"Blind lap {fit.blind_lap.name}: declared car {fit.baseline_prediction.lap_time_s:.3f} s vs "
        f"measured {fit.blind_lap.lap_time_s:.3f} s ({fit.baseline_error_s:+.3f} s).",
        f"Fitted car: {fit.blind_prediction.lap_time_s:.3f} s ({fit.blind_error_s:+.3f} s).",
    ]
    if fit.refusal is not None:
        lines.append(f"REFUSED: {fit.refusal.message}")
    else:
        lines.append(
            f"Twin may answer what-ifs: blind error {fit.blind_error_abs_s:.3f} s is inside the "
            f"{BLIND_ERROR_REFUSAL_S:.1f} s limit."
        )
    return " ".join(lines)
