"""ApexSim 2.0 distance-aligned telemetry residual diagnosis.

Takes a logged trace (CSV with ``distance_m`` or ``time_s``, ``speed_ms``,
``lat_g``, ``long_g`` and optionally ``steer_deg`` and ``damper_mm``), resamples
it onto the track's arc length, aligns it with an ApexSim 2.0 run, and reports
per-sector residuals plus a bounded physical diagnosis.

The diagnosis is a signature test, not a fit: the residual is correlated with
three candidate physical signatures (tire friction scaling, aero balance,
braking bias), the strongest one is reported with its correlation, and any
calibration suggestion is bounded to a range an engineer would accept at the
track. If the trace is synthetic, the diagnosis says so and refuses to claim
correlation, because a model compared with its own output proves nothing.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from suspensionlab.apexsim.lap_engine import LapResult
from suspensionlab.apexsim.track_3d import Track3D


class TelemetryError(ValueError):
    """The trace cannot be parsed or cannot be aligned with the run."""


REQUIRED_COLUMNS = ("speed_ms",)
COORDINATE_COLUMNS = ("distance_m", "time_s")


@dataclass
class TelemetryTrace:
    """A parsed, validated telemetry trace."""

    source: str
    distance_m: np.ndarray
    speed_ms: np.ndarray
    lat_g: np.ndarray
    long_g: np.ndarray
    steer_deg: Optional[np.ndarray]
    damper_mm: Optional[np.ndarray]
    synthetic: bool
    synthetic_source: Optional[str]
    column_map: Dict[str, str]

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "sample_count": int(self.distance_m.size),
            "distance_range_m": [float(self.distance_m[0]), float(self.distance_m[-1])],
            "synthetic": self.synthetic,
            "synthetic_source": self.synthetic_source,
            "column_map": dict(self.column_map),
        }


def parse_csv(
    text: str,
    *,
    source: str = "upload",
    synthetic: bool = False,
    synthetic_source: Optional[str] = None,
) -> TelemetryTrace:
    """Parse a telemetry CSV. Raises rather than guessing a missing column."""
    if not text or not text.strip():
        raise TelemetryError("the telemetry file is empty")
    reader = csv.reader(io.StringIO(text.strip()))
    try:
        header = next(reader)
    except StopIteration:
        raise TelemetryError("the telemetry file has no header row") from None

    index = {name.strip().lower(): i for i, name in enumerate(header)}
    column_map: Dict[str, str] = {}
    for canonical in REQUIRED_COLUMNS + ("distance_m", "time_s", "lat_g", "long_g", "steer_deg", "damper_mm"):
        if canonical in index:
            column_map[canonical] = header[index[canonical]].strip()

    missing = [c for c in REQUIRED_COLUMNS if c not in column_map]
    if missing:
        raise TelemetryError(f"telemetry is missing required column(s): {', '.join(missing)}")
    if not any(c in column_map for c in COORDINATE_COLUMNS):
        raise TelemetryError("telemetry needs a distance_m or a time_s column to align against the track")

    rows: List[List[float]] = []
    for line_number, row in enumerate(reader, start=2):
        if not row or all(not cell.strip() for cell in row):
            continue
        try:
            values = [float(row[index[column_map[c]]]) if c in column_map else math.nan for c in
                      ("distance_m", "time_s", "speed_ms", "lat_g", "long_g", "steer_deg", "damper_mm")]
        except (ValueError, IndexError) as exc:
            raise TelemetryError(f"line {line_number} is not numeric: {exc}") from None
        rows.append(values)

    if len(rows) < 10:
        raise TelemetryError(f"telemetry needs at least 10 samples, got {len(rows)}")

    data = np.array(rows, dtype=float)
    distance = data[:, 0]
    time = data[:, 1]
    speed = data[:, 2]
    lat = data[:, 3]
    longg = data[:, 4]
    steer = data[:, 5]
    damper = data[:, 6]

    if np.all(np.isnan(distance)):
        if np.all(np.isnan(time)):
            raise TelemetryError("telemetry has neither a distance nor a time column with values")
        if not np.all(np.diff(time[~np.isnan(time)]) > 0.0):
            raise TelemetryError("time_s must be strictly increasing")
        clean_time = time[~np.isnan(time)]
        clean_speed = speed[~np.isnan(time)]
        dt = np.diff(clean_time)
        distance = np.concatenate([[0.0], np.cumsum(0.5 * (clean_speed[1:] + clean_speed[:-1]) * dt)])
        mask = ~np.isnan(time)
        speed, lat, longg, steer, damper = speed[mask], lat[mask], longg[mask], steer[mask], damper[mask]
    else:
        mask = ~np.isnan(distance)
        distance, speed, lat, longg, steer, damper = (
            distance[mask], speed[mask], lat[mask], longg[mask], steer[mask], damper[mask]
        )

    if not np.all(np.isfinite(distance)) or not np.all(np.isfinite(speed)):
        raise TelemetryError("distance and speed must be finite on every sample")
    if not np.all(np.diff(distance) > 0.0):
        raise TelemetryError("distance_m must be strictly increasing")
    if np.any(speed < 0.0):
        raise TelemetryError("speed_ms must be non-negative")

    lat = np.nan_to_num(lat, nan=0.0)
    longg = np.nan_to_num(longg, nan=0.0)
    steer_clean = None if np.all(np.isnan(steer)) else np.nan_to_num(steer, nan=0.0)
    damper_clean = None if np.all(np.isnan(damper)) else np.nan_to_num(damper, nan=0.0)

    return TelemetryTrace(
        source=source,
        distance_m=distance,
        speed_ms=speed,
        lat_g=lat,
        long_g=longg,
        steer_deg=steer_clean,
        damper_mm=damper_clean,
        synthetic=synthetic,
        synthetic_source=synthetic_source,
        column_map=column_map,
    )


@dataclass
class SectorResidual:
    sector: int
    start_s_m: float
    end_s_m: float
    rmse_speed_ms: float
    peak_abs_error_ms: float
    bias_speed_ms: float
    rmse_lat_g: float
    rmse_long_g: float

    def to_dict(self) -> dict:
        return {
            "sector": self.sector,
            "start_s_m": self.start_s_m,
            "end_s_m": self.end_s_m,
            "rmse_speed_ms": self.rmse_speed_ms,
            "peak_abs_error_ms": self.peak_abs_error_ms,
            "bias_speed_ms": self.bias_speed_ms,
            "rmse_lat_g": self.rmse_lat_g,
            "rmse_long_g": self.rmse_long_g,
        }


@dataclass
class CalibrationSuggestion:
    parameter: str
    current_assumption: str
    suggested_delta: float
    unit: str
    bounded_to: float
    reason: str

    def to_dict(self) -> dict:
        return {
            "parameter": self.parameter,
            "current_assumption": self.current_assumption,
            "suggested_delta": self.suggested_delta,
            "unit": self.unit,
            "bounded_to": self.bounded_to,
            "reason": self.reason,
        }


@dataclass
class DiagnosisResult:
    verdict: str
    correlation_claimed: bool
    r_squared: Optional[float]
    sample_count: int
    alignment_offset_m: float
    sectors: List[SectorResidual]
    overall_rmse_speed_ms: float
    overall_peak_abs_error_ms: float
    dominant_hypothesis: Optional[str]
    hypothesis_scores: Dict[str, float]
    suggestions: List[CalibrationSuggestion]
    warnings: List[str]
    trace: dict

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "correlation_claimed": self.correlation_claimed,
            "r_squared": self.r_squared,
            "sample_count": self.sample_count,
            "alignment_offset_m": self.alignment_offset_m,
            "sectors": [s.to_dict() for s in self.sectors],
            "overall_rmse_speed_ms": self.overall_rmse_speed_ms,
            "overall_peak_abs_error_ms": self.overall_peak_abs_error_ms,
            "dominant_hypothesis": self.dominant_hypothesis,
            "hypothesis_scores": dict(self.hypothesis_scores),
            "suggestions": [s.to_dict() for s in self.suggestions],
            "warnings": list(self.warnings),
            "trace": dict(self.trace),
        }


def _normalise(values: np.ndarray) -> np.ndarray:
    span = float(np.max(values) - np.min(values))
    if span <= 0.0:
        return np.zeros_like(values)
    return (values - float(np.mean(values))) / span


def _correlation(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3:
        return 0.0
    a = a - a.mean()
    b = b - b.mean()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def diagnose(
    run: LapResult,
    trace: TelemetryTrace,
    track: Track3D,
    *,
    sectors: int = 4,
    offset_m: Optional[float] = None,
) -> DiagnosisResult:
    """Align the trace to the run by arc length and diagnose the residual."""
    if run.lap_time_s is None or run.speed_profile is None:
        raise TelemetryError("the run has no speed profile to compare against")
    if sectors < 1:
        raise TelemetryError("sectors must be at least 1")

    lap_length = float(track.length_m)
    span = float(trace.distance_m[-1] - trace.distance_m[0])
    if span < 0.95 * lap_length:
        raise TelemetryError(
            "the trace covers %.1f m of a %.1f m lap; a full lap is needed to align it"
            % (span, lap_length)
        )
    if span > 1.05 * lap_length:
        raise TelemetryError(
            "the trace covers %.1f m, more than one %.1f m lap; trim it to a single lap"
            % (span, lap_length)
        )

    def periodic(values: np.ndarray, query_s: np.ndarray) -> np.ndarray:
        extended_s = np.concatenate([track.s, track.s + lap_length])
        extended_v = np.concatenate([values, values])
        return np.interp(np.mod(query_s, lap_length), extended_s, extended_v)

    relative = trace.distance_m - trace.distance_m[0]
    if offset_m is None:
        # coarse then fine search for the arc-length offset with the best speed agreement
        coarse = np.linspace(0.0, lap_length, 181, endpoint=False)
        costs = [float(np.mean((trace.speed_ms - periodic(run.speed_profile, relative + shift)) ** 2)) for shift in coarse]
        best = int(np.argmin(costs))
        step = coarse[1] - coarse[0]
        fine = coarse[best] + np.linspace(-step, step, 21)
        fine_costs = [float(np.mean((trace.speed_ms - periodic(run.speed_profile, relative + shift)) ** 2)) for shift in fine]
        offset = float(fine[int(np.argmin(fine_costs))])
    else:
        offset = float(offset_m)

    aligned_s = np.mod(relative + offset, lap_length)
    order = np.argsort(aligned_s)
    aligned_s = aligned_s[order]

    measured_on_track = np.interp(track.s, aligned_s, trace.speed_ms[order])
    measured_lat_track = np.interp(track.s, aligned_s, trace.lat_g[order])
    measured_long_track = np.interp(track.s, aligned_s, trace.long_g[order])

    model_speed_track = run.speed_profile
    model_lat = run.lat_g
    model_long = run.long_g

    speed_error = measured_on_track - model_speed_track
    lat_error = measured_lat_track - model_lat
    long_error = measured_long_track - model_long

    sector_index = track.sector_index(sectors)
    sector_results: List[SectorResidual] = []
    for sector in range(sectors):
        mask = sector_index == sector
        if not np.any(mask):
            continue
        sector_results.append(
            SectorResidual(
                sector=sector,
                start_s_m=float(track.s[mask][0]),
                end_s_m=float(track.s[mask][-1]),
                rmse_speed_ms=float(np.sqrt(np.mean(speed_error[mask] ** 2))),
                peak_abs_error_ms=float(np.max(np.abs(speed_error[mask]))),
                bias_speed_ms=float(np.mean(speed_error[mask])),
                rmse_lat_g=float(np.sqrt(np.mean(lat_error[mask] ** 2))),
                rmse_long_g=float(np.sqrt(np.mean(long_error[mask] ** 2))),
            )
        )

    overall_rmse = float(np.sqrt(np.mean(speed_error ** 2)))
    overall_peak = float(np.max(np.abs(speed_error)))

    # signature test on the normalised residual
    relative_error = speed_error / np.maximum(model_speed_track, 1.0)
    signatures = {
        "tire_mu_scaling": _normalise(np.abs(model_lat)),
        "aero_balance": _normalise(model_speed_track ** 2 * np.abs(model_lat)),
        "braking_bias": _normalise(np.maximum(-model_long - 0.2, 0.0)),
    }
    scores = {name: _correlation(relative_error, signature) for name, signature in signatures.items()}
    best_name = max(scores, key=lambda k: abs(scores[k])) if scores else None
    dominant = best_name if best_name and abs(scores[best_name]) >= 0.25 else None

    warnings: List[str] = []
    suggestions: List[CalibrationSuggestion] = []
    correlation_claimed = False
    r_squared: Optional[float] = None

    if trace.synthetic:
        verdict = "NOT_CORRELATED_SYNTHETIC"
        warnings.append(
            "the trace is synthetic (%s); a model compared with its own output proves nothing, "
            "so no correlation is claimed and no calibration is suggested"
            % (trace.synthetic_source or "no source recorded")
        )
    else:
        total_variance = float(np.var(measured_on_track))
        mean_speed = float(np.mean(np.abs(measured_on_track)))
        variance_floor = (1e-4 * max(mean_speed, 1.0)) ** 2
        if total_variance <= variance_floor:
            # A flat speed trace has no variance for a correlation to explain; an R^2
            # computed against it is noise amplified by a near-zero denominator.
            r_squared = None
            correlation_claimed = False
            verdict = "NOT_CORRELATED"
            warnings.append(
                "the trace speed varies by less than 1e-4 of its mean (%.3g m/s^2 variance); "
                "there is no variance for a correlation to explain, so only residuals are reported"
                % total_variance
            )
        else:
            r_squared = float(1.0 - np.mean(speed_error ** 2) / total_variance)
            correlation_claimed = r_squared >= 0.90
            verdict = "CORRELATED" if correlation_claimed else "NOT_CORRELATED"
        if dominant == "tire_mu_scaling":
            delta = float(np.clip(np.mean(relative_error[np.abs(model_lat) > 0.5]), -0.10, 0.10))
            suggestions.append(
                CalibrationSuggestion(
                    parameter="tire_mu_scale",
                    current_assumption="manifest tire_mu_scale_front/rear",
                    suggested_delta=delta,
                    unit="fraction of peak friction",
                    bounded_to=0.10,
                    reason="speed error tracks the lateral demand, which is a friction-level signature",
                )
            )
        elif dominant == "aero_balance":
            delta = float(np.clip(np.corrcoef(relative_error, signatures["aero_balance"])[0, 1] * 0.03, -0.03, 0.03))
            suggestions.append(
                CalibrationSuggestion(
                    parameter="aero_balance_front",
                    current_assumption="front ClA share in the manifest",
                    suggested_delta=delta,
                    unit="fraction of front downforce",
                    bounded_to=0.03,
                    reason="speed error grows with speed squared in loaded corners, which is an aero balance signature",
                )
            )
        elif dominant == "braking_bias":
            delta = float(np.clip(np.mean(long_error[model_long < -0.2]), -0.05, 0.05))
            suggestions.append(
                CalibrationSuggestion(
                    parameter="brake_balance_front",
                    current_assumption="manifest brake_balance_front",
                    suggested_delta=delta,
                    unit="fraction of front brake force",
                    bounded_to=0.05,
                    reason="longitudinal error concentrates in braking zones, which is a brake balance signature",
                )
            )
        if dominant is None:
            warnings.append("no single physical signature dominates the residual")

    return DiagnosisResult(
        verdict=verdict,
        correlation_claimed=correlation_claimed,
        r_squared=r_squared,
        sample_count=int(trace.distance_m.size),
        alignment_offset_m=float(offset),
        sectors=sector_results,
        overall_rmse_speed_ms=overall_rmse,
        overall_peak_abs_error_ms=overall_peak,
        dominant_hypothesis=dominant,
        hypothesis_scores=scores,
        suggestions=suggestions,
        warnings=warnings,
        trace=trace.to_dict(),
    )
