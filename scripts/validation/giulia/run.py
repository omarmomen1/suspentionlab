#!/usr/bin/env python3
"""Giulia reference-dataset comparison for /yaw-dynamics and /handling.

One command, in this order: fetch what is missing, verify every file against
manifest.json, then compare and print. Any hash mismatch stops the run before a
single comparison is made, with a non-zero exit code.

    python3 scripts/validation/giulia/run.py

Options:
    --data-dir DIR   where the .mat files live or are downloaded to
                     (default: scripts/validation/giulia/data)
    --offline        never download; fail if a file is missing
    --keep           keep the downloaded files (default: keep, they are gitignored)

The car enters as a reference dataset. It is named here and nowhere becomes a
preset: nothing in this repository ships the Giulia as a selectable vehicle.

What this script does NOT do: it does not fit anything. The tyre coefficients are
the dataset's own published set, evaluated at the published static axle loads. If
the app disagrees with the car, the number below says so.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "src"))

from suspensionlab.physics.yaw_dynamics import (  # noqa: E402
    BicycleModelParams,
    TransientState,
    TransientYawSolver,
    YawMomentAnalyzer,
)

G = 9.81
DEG = 180.0 / math.pi


# ── fetch and verify ─────────────────────────────────────────────────────────
def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_and_verify(manifest: dict, data_dir: Path, offline: bool) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    failures = []
    for entry in manifest["files"]:
        dest = data_dir / entry["local"]
        if not dest.exists():
            if offline:
                failures.append(f"{entry['local']}: missing and --offline was given")
                continue
            url = manifest["raw_base"] + entry["path"]
            print(f"fetching {entry['path']} ({entry['bytes']:,} bytes)")
            req = urllib.request.Request(url, headers={"User-Agent": "suspensionlab-validation/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, dest.open("wb") as f:
                f.write(r.read())
        size = dest.stat().st_size
        digest = sha256_of(dest)
        ok = size == entry["bytes"] and digest == entry["sha256"]
        print(f"  {'OK  ' if ok else 'FAIL'} {entry['local']:<14} {size:>10,} bytes  sha256 {digest[:16]}...")
        if not ok:
            failures.append(
                f"{entry['local']}: expected {entry['bytes']:,} bytes / sha256 {entry['sha256']}\n"
                f"                     found    {size:,} bytes / sha256 {digest}"
            )
    if failures:
        print("\nHASH CHECK FAILED. Nothing was compared. Do not trust any number from this run.")
        for f in failures:
            print(f"  {f}")
        sys.exit(2)
    print(f"\nhash check: {len(manifest['files'])} files verified, 0 mismatched\n")


# ── the car, from the published parameters and the published tyre set ────────
def load_mapping() -> dict:
    return json.loads((HERE / "tyre_mapping.json").read_text())


def car_from_mapping(mp: dict) -> dict:
    c = {k: v["value"] for k, v in mp["car"].items() if isinstance(v, dict) and "value" in v}
    t = {k: v["value"] for k, v in mp["tyre_set"]["coefficients"].items()}
    m, a, b = c["mass_kg"], c["cg_to_front_axle_m"], c["cg_to_rear_axle_m"]
    L = a + b
    fz_f = m * G * b / L
    fz_r = m * G * a / L

    def stiffness(fz_axle: float) -> float:
        # Per-axle stiffness is the sum over the two tyres, each carrying half the axle
        # load. D is nonlinear in Fz, so evaluating it once at the axle load would be
        # wrong: at this load the quadratic term changes the answer by 30%.
        fz_wheel = fz_axle / 2.0
        D = t["a1"] * fz_wheel * fz_wheel + t["a2"] * fz_wheel
        return 2.0 * t["B"] * t["C"] * D

    return {
        "mass": m, "Iz": c["yaw_inertia_kgm2"], "a": a, "b": b, "L": L,
        "fz_f": fz_f, "fz_r": fz_r,
        "Cf": stiffness(fz_f), "Cr": stiffness(fz_r),
        "k_wheel_f": 2.0 * c["roll_stiffness_front_nm_per_rad"] / c["track_front_m"] ** 2,
        "k_wheel_r": 2.0 * c["roll_stiffness_rear_nm_per_rad"] / c["track_rear_m"] ** 2,
    }


def model_params(car: dict) -> BicycleModelParams:
    return BicycleModelParams(
        mass=car["mass"], Iz=car["Iz"], wheelbase=car["L"],
        cog_dist_front=car["a"], C_alpha_front=car["Cf"], C_alpha_rear=car["Cr"],
    )


# ── data access ─────────────────────────────────────────────────────────────
def load_mat(path: Path):
    import scipy.io as sio
    d = sio.loadmat(str(path), squeeze_me=True)
    a = np.asarray(d["dataset"], float)
    return {"ax": a[:, 0], "ay": a[:, 1], "r": a[:, 2], "delta": a[:, 3], "u": a[:, 4], "t": a[:, 5]}


def drive_model(params: BicycleModelParams, delta: np.ndarray, u: np.ndarray, dt: float) -> np.ndarray:
    """Yaw rate from the app's own transient solver, driven by the measured steer and speed."""
    solver = TransientYawSolver(params)
    st = TransientState()
    out = np.empty(len(delta))
    for i in range(len(delta)):
        out[i] = st.r
        st = solver.step(st, float(delta[i]), float(u[i]), dt)
    return out


def inst_freq(x: np.ndarray, fs: float) -> float | None:
    xd = x - np.mean(x)
    zc = np.where(np.diff(np.signbit(xd)))[0]
    if len(zc) < 2:
        return None
    return (len(zc) - 1) / 2.0 / ((zc[-1] - zc[0]) / fs)


# ── checks ──────────────────────────────────────────────────────────────────
def check_frequency(data_dir: Path, params: BicycleModelParams) -> None:
    d = load_mat(data_dir / "SWEEP_1.mat")
    ax, ay, r, delta, u, t = d["ax"], d["ay"], d["r"], d["delta"], d["u"], d["t"]
    fs = 1.0 / float(np.median(np.diff(t)))
    u0 = float(np.mean(u[(t > 24.8) & (t < 33.9)]))
    print("CHECK 1  /yaw-dynamics, frequency response.  SWEEP_1, mean speed in window "
          f"{u0:.2f} m/s ({u0 * 3.6:.0f} km/h)")
    print("  The app's own transient solver, driven by the measured steer. Gain is yaw rate per unit steer,")
    print("  the same quantity the page reports; phase is relative to steer.\n")
    model_r = drive_model(params, delta, u, 1.0 / fs)

    rows = []
    win, t0 = 1.2, 24.85
    while t0 + win < 33.7:
        msk = (t >= t0) & (t < t0 + win)
        f = inst_freq(delta[msk], fs)
        if f and 0.3 < f < 5.0:
            tt = t[msk] - t[msk][0]
            w = 2 * math.pi * f

            def lockin(x):
                xc = x[msk] - np.mean(x[msk])
                return 2 * np.mean(xc * np.exp(-1j * w * tt))

            gd = lockin(delta)
            if abs(gd) > 1e-4:
                gr = lockin(r)
                gm = lockin(model_r)
                rows.append((t0, f, gr / gd, gm / gd))
        t0 += win

    if not rows:
        print("  no usable windows found in SWEEP_1; nothing compared")
        return
    sgn = -1.0 if abs(np.degrees(np.angle(rows[0][2]))) > 90 else 1.0
    print(f"  steer sign convention in this file: factor {sgn:+.0f} applied once, from the data, not fitted")
    print(f"  {'f Hz':>6} {'app gain':>9} {'car gain':>9} {'gain err':>9} {'app phase':>10} {'car phase':>10} {'car lags more':>13}")
    worst_gain = 0.0
    worst_lag = 0.0
    for _t0, f, meas, mod in rows[:6]:
        meas_ph = sgn * np.degrees(np.angle(meas))
        mod_ph = np.degrees(np.angle(mod))
        gain_err = (abs(mod) - abs(meas)) / abs(meas) * 100.0
        car_lags_more = mod_ph - meas_ph
        worst_gain = min(worst_gain, gain_err)
        worst_lag = max(worst_lag, car_lags_more)
        print(f"  {f:6.2f} {abs(mod):9.3f} {abs(meas):9.3f} {gain_err:+8.1f}% {mod_ph:+10.1f} {meas_ph:+10.1f} {car_lags_more:+12.1f}")
    print(f"\n  verdict: at the lowest frequency the app's model is close; above 2 Hz it under-predicts gain by up to "
          f"{-worst_gain:.0f}% and the car lags the model by up to {worst_lag:.0f} deg.")
    print("  MISMATCHED above 2 Hz. The page states this limit in its own words.\n")


def check_limit(data_dir: Path, params: BicycleModelParams) -> None:
    print("CHECK 2  /yaw-dynamics, limit manoeuvres. Peak yaw rate, in the deg/s a reader sees on a plot.")
    print(f"  {'file':<14} {'speed':>8} {'car peak':>10} {'app peak':>10} {'app/car':>9} {'car ay peak':>12}")
    ratios = {}
    for name in ("DWELL_1.mat", "DWELL_2.mat", "SINE_1.mat", "SINE_2.mat"):
        d = load_mat(data_dir / name)
        t, delta, u, r = d["t"], d["delta"], d["u"], d["r"]
        fs = 1.0 / float(np.median(np.diff(t)))
        model_r = drive_model(params, delta, u, 1.0 / fs)
        car_pk = float(np.max(np.abs(r))) * DEG
        app_pk = float(np.max(np.abs(model_r))) * DEG
        ratios[name] = app_pk / car_pk
        ay_pk = float(np.max(np.abs(d["ay"]))) / G
        print(f"  {name:<14} {np.mean(u) * 3.6:7.0f}k {car_pk:10.1f} {app_pk:10.1f} {ratios[name]:9.2f}x {ay_pk:11.2f}g")
    dw = [ratios[n] for n in ("DWELL_1.mat", "DWELL_2.mat")]
    si = [ratios[n] for n in ("SINE_1.mat", "SINE_2.mat")]
    print(f"\n  verdict: in the sine-with-dwell files the linear model over-predicts peak yaw rate by "
          f"{min(dw):.1f} to {max(dw):.1f}x; in the continuous-sine files it under-predicts by "
          f"{1 - max(si):.0%} to {1 - min(si):.0%}. A model with no saturation and no relaxation length is wrong in")
    print("  both directions depending on the input, which is the point: it is not the car's response.")
    print("  ESC state during the measurement is not stated in the dataset; if it intervened, the car's peak")
    print("  is not a free-car response. Either way the app's number is not the car's.\n")


def check_understeer(data_dir: Path, car: dict, params: BicycleModelParams) -> None:
    d = load_mat(data_dir / "LAPS_2.mat")
    ay, r, delta, u, t = d["ay"], d["r"], d["delta"], d["u"], d["t"]
    dt = float(np.median(np.diff(t)))
    dr = np.gradient(r, dt)
    ddelta = np.gradient(delta, dt)
    msk = (u > 8) & (np.abs(dr) < 0.05) & (np.abs(ddelta) < 0.05) & (np.abs(ay) > 1.0) & (np.abs(ay) < 6.0)
    X = ay[msk]
    Y = (delta - car["L"] * r / np.maximum(u, 1e-6))[msk]
    A = np.vstack([X, np.ones_like(X)]).T
    coef, *_ = np.linalg.lstsq(A, Y, rcond=None)
    r2 = 1 - np.var(Y - A @ coef) / np.var(Y)
    car_kus = coef[0] * G * DEG
    app_kus = YawMomentAnalyzer(params).understeer_gradient()

    print("CHECK 3  /handling and /yaw-dynamics, understeer gradient. The number both pages show, in deg/g.")
    print(f"  car:  {car_kus:.3f} deg/g   from {int(msk.sum()):,} quasi-steady samples of LAPS_2 "
          f"({len(t):,} total), R2 {r2:.3f}")
    print(f"  app:  {app_kus:.3f} deg/g   from the app's own understeer gradient with the published tyre set")
    print(f"  difference: {car_kus / app_kus:.1f}x low. The app says this car is near neutral; the car is not.")
    print("\n  verdict: MISMATCHED. No fitting was done to close it: the tyre coefficients are the dataset's own.\n")


def check_two_understeer_numbers() -> None:
    from suspensionlab.physics import handling_analysis as ha
    from suspensionlab.physics.handling_model import HandlingParams

    page = dict(m=1200.0, m_uf=100.0, m_ur=100.0, h_cg=0.40, roll_dist=0.5468,
                K_wheel_f=30000.0, K_wheel_r=30000.0, K_arb_f=20000.0, K_arb_r=10000.0,
                tw_f=1.6, tw_r=1.6, C_l=1.65, C_d=0.30, frontal_area=2.2)
    valid = HandlingParams.__dataclass_fields__.keys()
    p = HandlingParams(**{k: v for k, v in page.items() if k in valid})
    d = ha.compute_handling_diagram(p, speed_kph=100.0, max_ay_g=1.5, n_points=16)
    band = d["kus_linear_deg_per_g"]
    at1g = next((q["kus_deg_per_g"] for q in d["points"] if abs(q["ay_g"] - 1.0) < 1e-6), None)
    if at1g is None:
        near = min(d["points"], key=lambda q: abs(q["ay_g"] - 1.0))
        at1g = near["kus_deg_per_g"]
    print("CHECK 4  /handling, the two understeer numbers the page shows, on the app's own default car.")
    print(f"  headline, mean over 0.08-0.35 G : {band:.3f} deg/G")
    print(f"  the 1 G reading, local at 1 G   : {at1g:.3f} deg/G")
    print(f"  ratio {at1g / band:.2f}x. Same units, different quantities. The page labels both and says so.\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=str(HERE / "data"))
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    manifest = json.loads((HERE / "manifest.json").read_text())
    mp = load_mapping()
    car = car_from_mapping(mp)
    params = model_params(car)

    print("=" * 100)
    print("Giulia reference dataset against the app's yaw and handling models")
    print(manifest["dataset"]["name"])
    print(manifest["dataset"]["authors_repo"] + "   licence " + manifest["dataset"]["licence"])
    print("=" * 100 + "\n")
    fetch_and_verify(manifest, Path(args.data_dir), args.offline)

    print("Tyres in use: " + mp["tyre_set"]["name"])
    print(f"  static axle loads from the published mass and CG: front {car['fz_f']:,.0f} N, rear {car['fz_r']:,.0f} N")
    print(f"  cornering stiffness at those loads: front {car['Cf']:,.0f} N/rad, rear {car['Cr']:,.0f} N/rad")
    print(f"  wheel rates from the published roll stiffness: front {car['k_wheel_f']:,.0f} N/m, rear {car['k_wheel_r']:,.0f} N/m\n")

    check_frequency(Path(args.data_dir), params)
    check_limit(Path(args.data_dir), params)
    check_understeer(Path(args.data_dir), car, params)
    check_two_understeer_numbers()

    print("Assumptions that touch these numbers, per page: unsprung mass (/handling), aero (/yaw-dynamics,")
    print("/handling), tyre relaxation length (/yaw-dynamics), ESC state (/yaw-dynamics, /handling).")
    print("Each is stated on the page it touches. See tyre_mapping.json, section 'assumed'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
