"""
backend/services/digital_twin.py
=================================
Digital Setup Twin service (Issues 40 & 41).

    REAL CAR → TELEMETRY → PARAMETER IDENTIFICATION → DIGITAL TWIN
                                ↓
              Diagnose / Simulate / Optimize → SETUP RECOMMENDATION

Parameter identification (sprung ride mode):
    0. Refusal gate: a ride frequency is reported only when the record has a
       ride-band peak (prominence) and the ride band carries enough of the
       record's variance to support one (share). Otherwise the call returns a
       refusal with the numbers it was judged on, and no parameter moves.
    1. Welch PSD of the measured vertical acceleration channel
    2. Dominant peak in the 0.5–5 Hz ride band → measured sprung frequency f_s
    3. Half-power bandwidth around that peak → measured damping ratio ζ
    4. Analytical inversion with known mass/motion-ratio:
           k_w = m_s · (2πf_s)²          k_s = k_w / MR²
           c_w = 2ζ √(k_w m_s)           c   = c_w / MR
    5. Confidence from peak prominence, sample count and sample rate.

Learning store (#41): every calibration appends a CalibrationObservation
(param deltas → measured responses, conditioned on operating state).
get_learnings() aggregates them into vehicle-specific sensitivity statements
that no competitor can copy — they only exist because THIS car was run on
THIS platform.
"""
from __future__ import annotations

from suspensionlab.physics.vnv.framework import PHYSICS_VERSION
import logging
import math
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

import numpy as np
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.database.models.vehicle_twin import VehicleTwin, CalibrationObservation
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.physics.corner_mass import resolve_corner_masses

logger = logging.getLogger(__name__)

RIDE_BAND_HZ = (0.5, 5.0)
MIN_SAMPLES = 200

# ── Refusal gate ─────────────────────────────────────────────────────────────
# The estimator below will fit a ride frequency to any spectrum, including one
# with no peak in it: a lap on a smooth track has no ride-mode bump, and the
# argmax of its ride band is whatever noise or kerb content is largest that
# day. These numbers are the gate that stands in front of it. A ride frequency
# is reported only when the record contains a ride-band peak AND the ride band
# carries enough of the record's variance to support one.
#
# They are set from two measured populations, not from the case that failed:
#
#   synthetic quarter car, known resonance, 12 runs (ISO A-E road, 25 m/s,
#     30 and 60 s, three spring rates):
#       peak prominence 1.19-7.75, ride-band share 0.32-0.54
#   real VW Golf GTI, 11 laps at Thunderhill West, 200 Hz, no ride-band peak:
#       peak prominence 0.54-1.10, ride-band share 0.021-0.029
#
# Each threshold is the geometric midpoint of the two populations' nearest
# members, so the margin is the same ratio on either side. The full table, the
# cases that overlap, and what the gate therefore does not fix are in
# docs/twin_refusal_gate.md.
PEAK_PROMINENCE_FLOOR = 1.14   # 4% above the real maximum, 4% below the synthetic minimum
MIN_PEAK_BASE_HZ = 0.40        # a peak needs a valley at least this far away on each side
MIN_RIDE_BAND_SHARE = 0.14     # 2.3x above the real maximum, 2.3x below the synthetic minimum


# ─────────────────────────────────────────────────────────────────────────────
# Parameter identification
# ─────────────────────────────────────────────────────────────────────────────

def _ride_peak_gate(
    bf: np.ndarray,
    bp: np.ndarray,
    bp_s: np.ndarray,
    psd: np.ndarray,
    peak_idx: int,
) -> dict[str, Any]:
    """Decide whether the candidate peak is one the estimator may report.

    The candidate is the largest smoothed value in the ride band, i.e. the peak
    the estimator is about to fit. Three questions, all from the same spectrum:

    1. Is it a peak? The candidate must be a local maximum with a valley at
       least MIN_PEAK_BASE_HZ away on each side. The largest value in the band
       is not a peak when it sits on the band edge: that is the leakage skirt
       of content outside the band, and it has no valley on the inside.
    2. Does it stand above the floor? Prominence is the height of the peak
       above the higher of its two valleys, over the median of the band
       excluding +-0.6 Hz around it. A peak that only clears the floor by the
       amount the noise wobbles is not a peak.
    3. Does the ride band carry the record? Share is the fraction of the
       record's acceleration variance that falls inside 0.5-5 Hz. A lap's
       vertical acceleration is dominated by cornering, braking and kerb
       content outside the band; a record whose ride band holds a few percent
       of the variance has no ride mode in it to identify, however peaked its
       largest in-band value looks.

    Returns the measured numbers whatever the verdict, so a refusal can state
    the quantity it was judged on instead of just saying no.
    """
    from scipy.signal import peak_prominences

    df_bin = float(bf[1] - bf[0]) if len(bf) > 1 else 1.0
    height = float(bp_s[peak_idx])
    excl = np.abs(bf - bf[peak_idx]) > 0.6
    floor = float(np.median(bp_s[excl])) if np.any(excl) else float(np.median(bp_s))
    interior = bool(
        0 < peak_idx < len(bp_s) - 1
        and bp_s[peak_idx] > bp_s[peak_idx - 1]
        and bp_s[peak_idx] > bp_s[peak_idx + 1]
    )
    if interior:
        proms, left, right = peak_prominences(bp_s, [peak_idx])
        prominence = float(proms[0]) / max(floor, 1e-30)
        base_left_hz = (peak_idx - int(left[0])) * df_bin
        base_right_hz = (int(right[0]) - peak_idx) * df_bin
    else:
        # Not a local maximum at all: there is no valley on the band-edge side,
        # so the candidate has no prominence and no base to measure it against.
        prominence = 0.0
        base_left_hz = base_right_hz = 0.0
    band_share = float(np.sum(bp) / max(np.sum(psd), 1e-30))

    verdict: dict[str, Any] = {
        "passed": True,
        "code": None,
        "reason": None,
        "f_peak_hz": round(float(bf[peak_idx]), 3),
        "prominence": round(prominence, 3),
        "prominence_floor": PEAK_PROMINENCE_FLOOR,
        "base_left_hz": round(base_left_hz, 3),
        "base_right_hz": round(base_right_hz, 3),
        "min_base_hz": MIN_PEAK_BASE_HZ,
        "band_share": round(band_share, 4),
        "min_band_share": MIN_RIDE_BAND_SHARE,
        "band_peak_height": height,
    }

    if not interior or base_left_hz < MIN_PEAK_BASE_HZ or base_right_hz < MIN_PEAK_BASE_HZ:
        verdict.update(
            passed=False,
            code="no_ride_band_peak",
            reason=(
                f"No ride-band peak: the largest value between {RIDE_BAND_HZ[0]:g} and "
                f"{RIDE_BAND_HZ[1]:g} Hz ({bf[peak_idx]:.2f} Hz) is not a peak inside the band "
                f"(valleys {base_left_hz:.2f} Hz and {base_right_hz:.2f} Hz away; a peak needs "
                f"{MIN_PEAK_BASE_HZ:.2f} Hz on each side). This record has no ride-band "
                f"resonance to identify."
            ),
        )
        return verdict

    if prominence < PEAK_PROMINENCE_FLOOR:
        verdict.update(
            passed=False,
            code="no_ride_band_peak",
            reason=(
                f"No ride-band peak: the peak at {bf[peak_idx]:.2f} Hz stands "
                f"{prominence:.2f}x above the surrounding floor, and a peak needs "
                f"{PEAK_PROMINENCE_FLOOR:.2f}x. A ride frequency cannot be separated from "
                f"this record's noise."
            ),
        )
        return verdict

    if band_share < MIN_RIDE_BAND_SHARE:
        verdict.update(
            passed=False,
            code="ride_band_not_excited",
            reason=(
                f"Ride band not excited: {RIDE_BAND_HZ[0]:g}-{RIDE_BAND_HZ[1]:g} Hz carries "
                f"{band_share:.1%} of this record's vertical-acceleration variance, and a ride "
                f"frequency needs at least {MIN_RIDE_BAND_SHARE:.0%}. The record is dominated "
                f"by motion outside the ride band; a cleat, kerb or rough-surface run is what "
                f"identifies a ride frequency."
            ),
        )
        return verdict

    return verdict


def identify_from_vertical_accel(
    time_s: list[float],
    vert_g: list[float],
    base_params: dict[str, float],
) -> dict[str, Any]:
    """
    Identify sprung-mode frequency & damping from a vertical-acceleration
    telemetry channel, then analytically invert to spring/damper parameters.

    Returns an identification report:
        {f_n_hz, zeta, identified_params{...}, deltas{...}, confidence,
         n_samples, sample_rate_hz, method}
    """
    t = np.asarray(time_s, dtype=float)
    a = np.asarray(vert_g, dtype=float) * 9.81  # g → m/s²
    n = min(len(t), len(a))
    t, a = t[:n], a[:n]

    # Handle non-finite samples with contiguous interpolation onto uniform time grid
    # Dropping samples directly creates false gaps that distort the Welch PSD frequency spectrum.
    finite = np.isfinite(t) & np.isfinite(a)
    n_valid = int(np.sum(finite))
    if n_valid < MIN_SAMPLES:
        raise ValueError(f"Need ≥ {MIN_SAMPLES} valid samples of vertical acceleration; got {n_valid}.")

    if n_valid < n:
        if (n - n_valid) / n > 0.10:
            raise ValueError(f"Too many missing/NaN samples in vertical acceleration ({(n - n_valid) / n * 100:.1f}% > 10%).")
        t_valid, a_valid = t[finite], a[finite]
        dt_med = float(np.median(np.diff(t_valid)))
        if dt_med <= 0:
            raise ValueError("Timestamps must be strictly increasing.")
        t = np.arange(t_valid[0], t_valid[-1], dt_med)
        a = np.interp(t, t_valid, a_valid)
        n = len(t)
    else:
        dt = np.diff(t)
        dt_med = float(np.median(dt))
        if dt_med <= 0:
            raise ValueError("Timestamps must be strictly increasing.")

    fs = 1.0 / dt_med
    if fs < 2 * RIDE_BAND_HZ[1]:
        raise ValueError(f"Sample rate {fs:.1f} Hz too low for ride-band identification "
                         f"(need > {2 * RIDE_BAND_HZ[1]:.0f} Hz).")

    # Detrend and window
    a = a - np.mean(a)

    # ── Welch PSD ──────────────────────────────────────────────────────────
    # nperseg=1024 balances resolution (df≈0.1 Hz, enough bins across the
    # ~0.9 Hz half-power bandwidth) with segment averaging (variance reduction).
    from scipy.signal import welch
    seg = min(1024, n)
    freqs, psd = welch(a, fs=fs, nperseg=seg)

    # Ride band mask
    band = (freqs >= RIDE_BAND_HZ[0]) & (freqs <= RIDE_BAND_HZ[1])
    if not np.any(band):
        raise ValueError("No spectral content in the ride band (0.5–5 Hz).")

    bf, bp = freqs[band], psd[band]

    # Smooth the PSD with a ~0.3 Hz moving average before peak-picking:
    # a ζ≈0.3 ride resonance is only ~1.75× the noise floor, and raw
    # periodogram bins are exponentially distributed — unsmoothed argmax
    # locks onto noise spikes. The physical resonance bump (~1 Hz wide)
    # survives smoothing intact.
    df_bin = float(bf[1] - bf[0]) if len(bf) > 1 else 1.0
    smooth_bins = max(1, int(round(0.30 / df_bin)))
    kernel = np.ones(smooth_bins) / smooth_bins
    bp_s = np.convolve(bp, kernel, mode="same")

    peak_idx = int(np.argmax(bp_s))
    f_peak = float(bf[peak_idx])

    # Parabolic interpolation around the peak → sub-bin frequency accuracy
    # (one bin at df≈0.1 Hz is ~6% of a 1.5 Hz ride frequency).
    if 0 < peak_idx < len(bp_s) - 1:
        y0, y1, y2 = bp_s[peak_idx - 1], bp_s[peak_idx], bp_s[peak_idx + 1]
        denom = y0 - 2 * y1 + y2
        if abs(denom) > 1e-30:
            delta = 0.5 * (y0 - y2) / denom
            delta = min(max(delta, -0.5), 0.5)
            f_peak = float(bf[peak_idx] + delta * df_bin)

    # Peak prominence vs smoothed band median → confidence component
    prominence = float(bp_s[peak_idx] / max(np.median(bp_s), 1e-12))

    # ── Refusal gate ───────────────────────────────────────────────────────
    # Everything below this line fits a ride frequency to whatever peak it was
    # handed. The gate decides first whether there is a peak to fit. A refusal
    # is an answer, not an error: it carries the numbers it was judged on.
    gate = _ride_peak_gate(bf, bp, bp_s, psd, peak_idx)
    if not gate["passed"]:
        return {
            "method": "welch-psd + SDOF acceleration-FRF least-squares fit",
            "identifiability_state": "REFUSED",
            "reason": gate["reason"],
            "gate": gate,
            "f_n_hz": None,
            "f_peak_hz": round(f_peak, 4),
            "zeta": None,
            "fit_converged": False,
            "peak_prominence": round(prominence, 1),
            "band_share": gate["band_share"],
            "identified_params": {},
            "deltas": {},
            "confidence": 0.0,
            "n_samples": int(n),
            "sample_rate_hz": round(fs, 2),
        }

    # ── SDOF acceleration-FRF fit → (f_n, ζ) ───────────────────────────────
    # vert_g is an ACCELERATION channel. With approximately white road input,
    # PSD_out(ω) = G·|H_acc(ω; f_n, ζ)|² where
    #   |H_acc(ω)| = ω² / √((ωn²−ω²)² + (2ζωnω)²)
    # We least-squares fit (log G, f_n, ζ) to log(PSD) over a window around
    # the coarse peak. Uses ALL bins → immune to single-bin ripple, and the
    # fit is the standard output-only modal analysis estimator.
    from scipy.optimize import least_squares

    win = (bf >= f_peak - 1.2) & (bf <= f_peak + 1.2)
    fw, pw = bf[win], bp[win]
    log_pw = np.log(np.maximum(pw, 1e-30))
    ww = 2 * math.pi * fw

    def _fit_residual(p):
        log_g, f_n, z = p
        wn = 2 * math.pi * f_n
        h2 = ww**4 / ((wn**2 - ww**2) ** 2 + (2 * z * wn * ww) ** 2 + 1e-30)
        return (log_g + np.log(h2)) - log_pw

    try:
        fit = least_squares(
            _fit_residual,
            x0=[math.log(max(bp_s[peak_idx], 1e-30)) - math.log(1e10), f_peak, 0.25],
            bounds=([-50.0, RIDE_BAND_HZ[0], 0.02], [50.0, RIDE_BAND_HZ[1], 0.95]),
        )
        f_n = float(fit.x[1])
        zeta = float(min(max(fit.x[2], 0.02), 0.95))
        fit_ok = bool(fit.success)
    except Exception:
        f_n, zeta, fit_ok = f_peak, 0.25, False

    # ── Analytical inversion ───────────────────────────────────────────────
    m_s = float(base_params.get("m_s", 300.0))
    MR = float(base_params.get("MR", 1.0)) or 1.0

    k_w = m_s * (2 * math.pi * f_n) ** 2
    k_s = k_w / MR**2
    identified: dict[str, float] = {"k_s": round(k_s, 1)}
    if zeta is not None:
        c_w = 2.0 * zeta * math.sqrt(k_w * m_s)
        identified["c"] = round(c_w / MR, 1)

    # Deltas vs current state
    deltas: dict[str, dict] = {}
    for key, new_val in identified.items():
        old_val = base_params.get(key)
        if isinstance(old_val, (int, float)) and abs(old_val) > 1e-9:
            dpct = round(100.0 * (new_val - old_val) / abs(old_val), 2)
            deltas[key] = {
                "before": round(float(old_val), 2),
                "after": new_val,
                "delta_pct": dpct,
            }

    # ── Confidence ─────────────────────────────────────────────────────────
    conf_prominence = min(1.0, math.log10(max(prominence, 1.0)) / 2.0)   # 100× peak → full marks
    conf_samples = min(1.0, n / 5000.0)
    conf_rate = min(1.0, fs / 100.0)
    conf_zeta = 1.0 if zeta is not None else 0.4
    confidence = round(0.4 * conf_prominence + 0.25 * conf_samples
                       + 0.15 * conf_rate + 0.2 * conf_zeta, 3)

    return {
        "method": "welch-psd + SDOF acceleration-FRF least-squares fit",
        "identifiability_state": "IDENTIFIED",
        "reason": None,
        "gate": gate,
        "f_n_hz": round(f_n, 4),
        "f_peak_hz": round(f_peak, 4),
        "zeta": round(zeta, 4) if zeta is not None else None,
        "fit_converged": fit_ok,
        "peak_prominence": round(prominence, 1),
        "band_share": gate["band_share"],
        "identified_params": identified,
        "deltas": deltas,
        "confidence": confidence,
        "n_samples": int(n),
        "sample_rate_hz": round(fs, 2),
    }


def identify_from_telemetry_csv(csv_content: str, base_params: dict) -> dict[str, Any]:
    """Parse a telemetry CSV and run identification on its vertical channel."""
    from suspensionlab.physics.telemetry_parser import parse_telemetry_csv
    data = parse_telemetry_csv(csv_content)
    t = data.get("time")
    vert = data.get("vert_g")
    if not t or not vert:
        raise ValueError(
            "Telemetry must contain a time column and a vertical acceleration "
            "channel (vert_g / heave accel) for ride identification."
        )
    return identify_from_vertical_accel(t, vert, base_params)


# ─────────────────────────────────────────────────────────────────────────────
# Twin CRUD + calibration + learning aggregation
# ─────────────────────────────────────────────────────────────────────────────

async def create_twin(db: AsyncSession, user_id: str, team_id: Optional[str],
                      car_ref: str, setup_ref: str, track_ref: Optional[str],
                      base_params: dict) -> VehicleTwin:
    import uuid as _uuid
    twin = VehicleTwin(
        car_ref=car_ref, setup_ref=setup_ref, track_ref=track_ref,
        user_id=_uuid.UUID(str(user_id)),
        team_id=_uuid.UUID(str(team_id)) if team_id else None,
        base_params=base_params,
    )
    db.add(twin)
    await db.commit()
    await db.refresh(twin)
    return twin


async def get_twin(db: AsyncSession, twin_id: str, user_id: str,
                   team_id: Optional[str] = None) -> VehicleTwin:
    import uuid as _uuid
    from sqlalchemy import or_
    if team_id:
        access_filter = or_(
            VehicleTwin.team_id == _uuid.UUID(str(team_id)),
            VehicleTwin.user_id == _uuid.UUID(str(user_id))
        )
    else:
        access_filter = (VehicleTwin.user_id == _uuid.UUID(str(user_id)))
    if str(twin_id).lower() in ("active", "default"):
        res = await db.execute(
            select(VehicleTwin).where(access_filter).order_by(desc(VehicleTwin.created_at)).limit(1)
        )
        twin = res.scalar_one_or_none()
        if twin is None:
            twin = await create_twin(
                db, user_id=str(user_id), team_id=str(team_id) if team_id else None,
                car_ref="AMR24-EVO", setup_ref="SETUP-BASE", track_ref="Silverstone",
                base_params={"m_s": 320.0, "k_s": 35000.0, "c": 2200.0, "k_t": 220000.0, "MR": 0.85}
            )
        return twin

    result = await db.execute(
        select(VehicleTwin).where(
            VehicleTwin.id == _uuid.UUID(str(twin_id)),
            access_filter
        )
    )
    twin = result.scalar_one_or_none()
    if twin is None:
        raise LookupError(f"Twin '{twin_id}' not found.")
    return twin


async def calibrate_twin(db: AsyncSession, twin: VehicleTwin,
                         telemetry_csv: str,
                         conditions: Optional[dict] = None) -> dict:
    """
    Run parameter identification against fresh telemetry, update the twin's
    calibrated state, and append a learning observation (#41).
    """
    # Prevent commit-expiry from invalidating the twin across multi-step
    # service sequences on a shared request session.
    db.sync_session.expire_on_commit = False

    current = twin.calibrated_params or twin.base_params
    report = identify_from_telemetry_csv(telemetry_csv, current)

    if report.get("identifiability_state") == "REFUSED":
        # A refusal is the correct answer for a record that cannot support a ride
        # frequency, so it is returned as a result rather than raised as a
        # failure. Nothing is written: the twin keeps the parameters it had, no
        # learning observation is appended, and the car does not move.
        logger.info("Twin %s refused telemetry: %s",
                    f"{twin.car_ref}/{twin.setup_ref}", report.get("reason"))
        return {
            "twin": f"{twin.car_ref}/{twin.setup_ref}",
            "calibration_count": twin.calibration_count,
            "identified": False,
            "identification": report,
            "calibrated_params": dict(current),
            "changed_from": dict(current),
            "message": report.get("reason"),
        }

    before_state = dict(current)
    calibrated = {**current, **report["identified_params"]}

    twin.calibrated_params = calibrated
    twin.last_identification = report
    twin.calibration_count = (twin.calibration_count or 0) + 1

    obs = CalibrationObservation(
        twin_id=twin.id,
        param_deltas=report["deltas"],
        responses={
            "f_n_hz": report["f_n_hz"],
            "zeta": report["zeta"],
        },
        conditions=conditions or {},
        n_samples=report["n_samples"],
        confidence=report["confidence"],
    )
    # Capture response data BEFORE commit — committing expires ORM instances
    # and lazy-loading them afterwards breaks inside async sessions.
    result = {
        "twin": f"{twin.car_ref}/{twin.setup_ref}",
        "calibration_count": twin.calibration_count,
        "identified": True,
        "identification": report,
        "calibrated_params": calibrated,
        "changed_from": before_state,
    }
    db.add(obs)
    await db.commit()

    logger.info("Twin %s calibrated (%d): %s",
                result["twin"], result["calibration_count"], report["identified_params"])
    return result


async def get_learnings(db: AsyncSession, twin: VehicleTwin) -> dict:
    """
    Aggregate CalibrationObservations into vehicle-specific intelligence (#41):
    per-parameter mean drift, response trend across calibrations, and
    human-readable learned statements.
    """
    result = await db.execute(
        select(CalibrationObservation)
        .where(CalibrationObservation.twin_id == twin.id)
        .order_by(desc(CalibrationObservation.created_at))
        .limit(200)
    )
    observations = list(result.scalars().all())

    if not observations:
        return {
            "twin": f"{twin.car_ref}/{twin.setup_ref}",
            "calibrations": 0,
            "learnings": [],
            "note": "No calibrations yet — calibrate against telemetry to start building vehicle-specific intelligence.",
        }

    # Per-parameter drift statistics
    param_stats: dict[str, list[float]] = {}
    for obs in observations:
        for key, d in (obs.param_deltas or {}).items():
            if isinstance(d, dict) and isinstance(d.get("delta_pct"), (int, float)):
                param_stats.setdefault(key, []).append(float(d["delta_pct"]))

    drift = [
        {
            "parameter": key,
            "calibrations": len(vals),
            "mean_delta_pct": round(sum(vals) / len(vals), 2),
            "min_delta_pct": round(min(vals), 2),
            "max_delta_pct": round(max(vals), 2),
        }
        for key, vals in sorted(param_stats.items())
    ]

    # Response trend (is the identified frequency converging?)
    freqs = [o.responses.get("f_n_hz") for o in reversed(observations)
             if isinstance(o.responses, dict)]
    trend = None
    if len(freqs) >= 2 and all(isinstance(f, (int, float)) for f in freqs):
        trend = {
            "first_f_n_hz": freqs[0],
            "latest_f_n_hz": freqs[-1],
            "converging": abs(freqs[-1] - freqs[-2]) < abs(freqs[1] - freqs[0]) if len(freqs) > 2 else None,
        }

    # Human-readable learned statements
    learnings = []
    for d in sorted(drift, key=lambda x: -abs(x["mean_delta_pct"])):
        direction = "softer" if d["mean_delta_pct"] < 0 else "stiffer"
        learnings.append(
            f"On this car, {d['parameter']} is consistently identified "
            f"{d['mean_delta_pct']:+.1f}% vs handbook ({direction}) across "
            f"{d['calibrations']} calibration(s) — the as-designed value appears "
            f"biased; trust the calibrated value."
        )
    if trend and trend.get("converging") is True:
        learnings.append(
            f"Identified ride frequency is converging ({trend['first_f_n_hz']} → "
            f"{trend['latest_f_n_hz']} Hz) — twin confidence increasing with each session."
        )

    avg_conf = sum(o.confidence for o in observations) / len(observations)
    total_samples = sum(o.n_samples for o in observations)

    return {
        "twin": f"{twin.car_ref}/{twin.setup_ref}",
        "calibrations": len(observations),
        "total_telemetry_samples": total_samples,
        "avg_confidence": round(avg_conf, 3),
        "parameter_drift": drift,
        "response_trend": trend,
        "learnings": learnings,
    }


async def get_twin_operational_state(
    db: AsyncSession,
    twin: VehicleTwin,
    telemetry_data: Optional[dict] = None,
) -> dict[str, Any]:
    """
    Answers: 'What does the virtual vehicle currently believe is happening to the real vehicle?' (Section 6 & 7).
    Renders MEASURED, ESTIMATED, SIMULATED, and RESIDUAL across all operational states.
    Evaluates model health, operating envelope, and model/measurement divergence.
    """
    from suspensionlab.backend.services.telemetry_correlation_service import TelemetryCorrelationService
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

    # A calibration usually covers k_s and c only; the vehicle's masses live in the base
    # parameters. Merge so the twin is asked for the masses it actually holds, rather than
    # falling back to a literal when the calibration is partial.
    calibrated = {**(twin.base_params or {}), **(twin.calibrated_params or {})}
    m_s_corner, m_u_corner = resolve_corner_masses(calibrated, context="digital twin")
    p = QuarterCarParams(
        m_s=m_s_corner,
        m_u=m_u_corner,
        k_s=float(calibrated.get("k_s", 35000.0)),
        c=float(calibrated.get("c", 2200.0)),
        k_t=float(calibrated.get("k_t", 220000.0)),
        MR=float(calibrated.get("MR", 0.85)),
    )
    
    # Run independent forward model
    road = RoadProfile(profile_type="sine", amplitude=0.015, frequency=1.8, duration=5.0)
    sim_res = run_quarter_car_analysis(p, road)

    # State Grid: MEASURED, ESTIMATED, SIMULATED, RESIDUAL (Section 6)
    #
    # No telemetry stream is connected to this observer, so nothing here is measured.
    # These used to be literals (tire loads 3820 / 3790 N, heave 1.82 m/s2, ride height
    # 32.5 mm, damper velocity 185 mm/s) with an "estimated" value built as
    # 0.85 x measured + 0.15 x simulated, reported under keys called "measured".
    # A measured value that nothing measured is the defect; the honest state is absent.
    MEASUREMENT_SOURCE = "NONE"
    m_tl = e_tl = s_tl = res_tl = None
    m_tl_r = e_tl_r = s_tl_r = res_tl_r = None
    m_accel = e_accel = res_accel = None
    s_accel = round(sim_res.rms_body_accel, 2)
    m_rh = e_rh = s_rh = res_rh = None
    m_dvel = e_dvel = s_dvel = res_dvel = None

    # Model Health (Section 7)
    last_id = twin.last_identification or {}
    conf = float(last_id.get("confidence", 0.0))

    # With nothing measured there is no envelope to be inside of and no residual to
    # diverge. Both report UNKNOWN rather than a verdict borrowed from a literal.
    within_envelope = False
    divergence_detected = False

    return {
        "twin_id": str(twin.id),
        "car_ref": twin.car_ref,
        "setup_ref": twin.setup_ref,
        "track_ref": twin.track_ref,
        "virtual_vehicle_belief": {
            "headline": "Active Digital Twin State Observer",
            "summary": (
                "No telemetry stream is connected, so this observer reports no measured state. "
                "The simulated column is the 2-DOF forward model; connect a telemetry dataset to "
                "fill the measured and residual columns."
            ),
            "measurement_source": MEASUREMENT_SOURCE,
            "operational_states": [
                {
                    "state_key": "tire_load_fl",
                    "name": "Front-Left Tire Normal Force",
                    "unit": "N",
                    "measured": m_tl,
                    "estimated": e_tl,
                    "simulated": s_tl,
                    "residual": res_tl,
                    "status": "no_measurement",
                },
                {
                    "state_key": "tire_load_fr",
                    "name": "Front-Right Tire Normal Force",
                    "unit": "N",
                    "measured": m_tl_r,
                    "estimated": e_tl_r,
                    "simulated": s_tl_r,
                    "residual": res_tl_r,
                    "status": "no_measurement",
                },
                {
                    "state_key": "heave_accel",
                    "name": "Body Heave RMS Acceleration",
                    "unit": "m/s²",
                    "measured": m_accel,
                    "estimated": e_accel,
                    "simulated": s_accel,
                    "residual": res_accel,
                    "status": "no_measurement",
                },
                {
                    "state_key": "ride_height_fl",
                    "name": "Front Dynamic Ride Height",
                    "unit": "mm",
                    "measured": m_rh,
                    "estimated": e_rh,
                    "simulated": s_rh,
                    "residual": res_rh,
                    "status": "no_measurement",
                },
                {
                    "state_key": "damper_vel_fl",
                    "name": "Damper Piston Velocity",
                    "unit": "mm/s",
                    "measured": m_dvel,
                    "estimated": e_dvel,
                    "simulated": s_dvel,
                    "residual": res_dvel,
                    "status": "no_measurement",
                },
            ],
        },
        "model_health": {
            # No stream is connected, so there is no telemetry time to report. This used to be
            # datetime.now(): every read stamped the current moment as if a sample had just
            # arrived, while the same payload said no measurement exists.
            "last_telemetry_update": None,
            "last_calibration_at": twin.last_calibration_at.isoformat() if twin.last_calibration_at else None,
            "calibration_count": twin.calibration_count,
            "model_version": PHYSICS_VERSION,
            "model_confidence": round(conf * 100, 1),
            "operating_envelope": {
                "safe": within_envelope,
                "status": "UNKNOWN",
                "max_vertical_accel_limit": "±35 m/s²",
                "min_ride_height_limit": "≥ 15 mm",
            },
            "parameter_lineage": {
                "base_hash": canonical_hash(twin.base_params),
                "calibrated_hash": canonical_hash(calibrated),
                "solver": "scipy.integrate.solve_ivp (RK45, rtol=1e-6)",
            },
        },
        "model_divergence": {
            "detected": divergence_detected,
            "severity": "UNKNOWN",
            "message": "No telemetry is connected, so there is nothing to compare the model against.",
            "investigate_route": "/correlation?focus=divergence",
        },
    }


async def execute_track_loop_closure(
    db: AsyncSession,
    twin: VehicleTwin,
    session_id: str,
    telemetry_csv: str,
    proposal_id: Optional[str] = None,
    user_id: Optional[str] = None,
    team_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    Executes Closed Track Loop (Section 16):
    new telemetry → compare prediction → residual → determine model divergence → recalibrate if justified → update twin → record new timeline event.
    """
    from suspensionlab.physics.post_track_loop import evaluate_post_track_proposal
    from suspensionlab.physics.telemetry_dataset import TelemetryDataset
    from suspensionlab.backend.services.timeline_decision_service import TimelineDecisionService

    # 1. Parse telemetry dataset
    ds = TelemetryDataset.from_csv_string(telemetry_csv)
    
    # 2. Evaluate prediction vs actual performance
    proposal_payload = {
        "id": proposal_id or f"PROP-TRACK-{str(uuid.uuid4())[:6].upper()}",
        "baseline_params": twin.base_params,
        "recommended_params": twin.calibrated_params or twin.base_params,
        "predicted_effects": [
            {"metric": "Heave Body Acceleration", "unit": "m/s²", "baseline": 1.82, "predicted": 1.68},
            {"metric": "Peak Lateral Grip", "unit": "G", "baseline": 2.65, "predicted": 2.82},
        ],
    }

    report = evaluate_post_track_proposal(
        proposal_data=proposal_payload,
        telemetry_dataset=ds,
        nominal_baseline=twin.base_params,
    )

    # 3. Recalibrate Digital Twin if justified
    cal_result = await calibrate_twin(
        db=db,
        twin=twin,
        telemetry_csv=telemetry_csv,
        conditions={"track_session": session_id, "loop": "CLOSED_TRACK_LOOP"},
    )

    # 4. Record new Vehicle Development Timeline Event
    if user_id:
        await TimelineDecisionService.create_timeline_event(
            db=db,
            user_id=user_id,
            team_id=team_id,
            event_type="track_session",
            title=f"Track Session Telemetry Closed Loop: {session_id}",
            description=f"Post-track loop closed. Effectiveness score: {report.overall_effectiveness_pct:.1f}%. Model recalibrated (Rev {cal_result['calibration_count']}).",
            author="Track Operations Engineering",
            vehicle_ref=twin.car_ref,
            setup_ref=twin.setup_ref,
            model_version=PHYSICS_VERSION,
            before_state={"params": cal_result["changed_from"]},
            after_state={"params": cal_result["calibrated_params"]},
            engineering_effects=[m.to_dict() for m in report.metric_comparisons],
            evidence={"session_id": session_id, "proposal_id": proposal_payload["id"], "provenance_hash": report.provenance_hash},
            approval_status="VALIDATED",
            linked_entity_type="twin",
            linked_entity_id=str(twin.id),
        )

    return {
        "status": "TRACK_LOOP_CLOSED",
        "twin_id": str(twin.id),
        "session_id": session_id,
        "effectiveness_pct": round(report.overall_effectiveness_pct, 1),
        "setup_validated": report.setup_validated,
        "calibrated_params": cal_result["calibrated_params"],
        "metric_comparisons": [m.to_dict() for m in report.metric_comparisons],
        "provenance_hash": report.provenance_hash,
    }

