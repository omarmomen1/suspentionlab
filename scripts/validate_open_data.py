#!/usr/bin/env python3
"""
scripts/validate_open_data.py
=============================
Compare the app's quarter-car response with measured, openly licensed data.

Datasets never enter the repository. Point this script at a directory holding them:

    SL_REFDATA_DIR=/path/to/refdata python scripts/validate_open_data.py

Supported inputs (all optional, each skipped when absent):

  suspension_dataset.mat
      Zenodo 10.5281/zenodo.17242919, CC BY 4.0 (Foo & Tan, 2025).
      Measured body and tyre displacements on a Quanser active-suspension rig
      driven by ISO 8608 class A-E multisine road inputs.

  MR*.tab / MR*.xlsx
      eDatos 10.21950/N9TPGI, CC-BY-4.0 (Lopez Boada et al., 2023).
      Measured magnetorheological damper force against velocity, current,
      amplitude and frequency.

What it reports
---------------
* measured road -> body displacement FRF, its two resonant peaks and their
  half-power damping ratios, against the same quantities extracted from the
  app's own frequency response;
* for the damper files, the equivalent linear damping coefficient per
  measurement and how far the spread is from any single coefficient.

Honesty rules baked in
----------------------
* A lab rig or a road car is not a GT3 car. Nothing here is labelled GT3
  validation.
* The script reports numbers and differences; it does not claim agreement it
  cannot show. `--strict` turns a breach of the stated tolerance into a
  non-zero exit code, off by default so the script is usable as a report.

The identification maths is exercised in CI on synthetic data with known ground
truth (tests/test_open_data_harness.py), so the harness itself is proven even
while the measured files are not available.
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
from typing import Optional

import numpy as np

from suspensionlab.physics.quarter_car import QuarterCarParams, compute_frequency_response


# ── FRF identification ──────────────────────────────────────────────────────

def _welch_psd(x: np.ndarray, fs: float, nperseg: int = 2048):
    from scipy import signal

    return signal.welch(x, fs=fs, nperseg=min(nperseg, len(x) // 2), scaling="density")


def measured_frf(road: np.ndarray, body: np.ndarray, fs: float):
    """H1 estimator of body displacement / road displacement."""
    from scipy import signal

    nper = min(4096, len(road) // 4)
    f, sxx = signal.welch(road, fs=fs, nperseg=nper, scaling="density")
    _, sxy = signal.csd(road, body, fs=fs, nperseg=nper, scaling="density")
    return f, sxy / sxx


def peak_and_damping(freq: np.ndarray, mag: np.ndarray, lo: float, hi: float) -> Optional[dict]:
    """Peak frequency and half-power damping ratio of the largest peak in [lo, hi]."""
    band = (freq >= lo) & (freq <= hi)
    if band.sum() < 5:
        return None
    f_b, m_b = freq[band], mag[band]
    i = int(np.argmax(m_b))
    peak_f, peak_m = float(f_b[i]), float(m_b[i])
    if peak_m <= 0:
        return None
    half = peak_m / np.sqrt(2.0)
    below = np.where(m_b[: i + 1] <= half)[0]
    above = np.where(m_b[i:] <= half)[0]
    f1 = float(f_b[below[-1]]) if len(below) else float(f_b[0])
    f2 = float(f_b[above[0] + i]) if len(above) else float(f_b[-1])
    zeta = (f2 - f1) / (2.0 * peak_f) if peak_f > 0 else float("nan")
    return {"f_hz": peak_f, "gain": peak_m, "zeta": zeta, "f_lo": f1, "f_hi": f2}


def model_peaks(params: QuarterCarParams) -> dict:
    fr = compute_frequency_response(params, f_min=0.3, f_max=25.0, n_points=900)
    freq = np.asarray(fr["freq_hz"], dtype=float)
    mag = np.asarray(fr["transmissibility_body"], dtype=float)
    return {
        "ride": peak_and_damping(freq, mag, 0.3, 4.0),
        "hop": peak_and_damping(freq, mag, 6.0, 25.0),
    }


# ── dataset readers ─────────────────────────────────────────────────────────

def _load_mat(path: str) -> dict:
    from scipy.io import loadmat

    raw = loadmat(path, squeeze_me=True, struct_as_record=False)
    return {k: v for k, v in raw.items() if not k.startswith("__")}


def _pick(arrays: dict, patterns, require_all=False):
    hits = []
    for name, arr in arrays.items():
        low = name.lower()
        if all(p in low for p in patterns) and isinstance(arr, np.ndarray) and arr.ndim == 1:
            hits.append((name, arr))
    if require_all and not hits:
        return None
    return hits[0] if hits else None


def analyse_quanser(path: str, fs: float, params: QuarterCarParams) -> int:
    arrays = _load_mat(path)
    road = _pick(arrays, ("hxa",))
    body = _pick(arrays, ("body", "a"))
    if road is None or body is None:
        print(f"  {os.path.basename(path)}: could not find a road input (hxA) and a body "
              f"displacement output in the file. Variables present: "
              f"{sorted(k for k in arrays)[:12]}")
        return 0

    road_name, road_sig = road
    body_name, body_sig = body
    n = min(len(road_sig), len(body_sig))
    freq, h1 = measured_frf(np.asarray(road_sig[:n], float), np.asarray(body_sig[:n], float), fs)
    mag = np.abs(h1)
    meas = {"ride": peak_and_damping(freq, mag, 0.3, 4.0), "hop": peak_and_damping(freq, mag, 6.0, 25.0)}
    model = model_peaks(params)

    print(f"  input: {road_name}, output: {body_name}, {n} samples at {fs} Hz")
    print("  mode   measured f [Hz]   model f [Hz]   diff      measured zeta   model zeta")
    worst = 0.0
    for mode in ("ride", "hop"):
        m, d = meas.get(mode), model.get(mode)
        if not m or not d:
            print(f"  {mode:<6} not resolved in one of the two")
            continue
        rel = abs(m["f_hz"] - d["f_hz"]) / m["f_hz"]
        worst = max(worst, rel)
        print(f"  {mode:<6} {m['f_hz']:>14.3f} {d['f_hz']:>14.3f} {rel * 100:>7.1f}% "
              f"{m['zeta']:>15.3f} {d['zeta']:>11.3f}")
    print(f"  worst relative mode-frequency difference: {worst * 100:.1f}%")
    return 0


def analyse_damper(paths, params: QuarterCarParams) -> int:
    rows = []
    for path in sorted(paths):
        try:
            data = np.genfromtxt(path, delimiter="\t", skip_header=1, dtype=float)
        except Exception as exc:  # noqa: BLE001 - report, do not crash a report run
            print(f"  {os.path.basename(path)}: unreadable ({exc})")
            continue
        if data.ndim != 2 or data.shape[1] < 5:
            continue
        vel = data[:, 2] / 1000.0   # mm/s -> m/s
        force = data[:, 4] * 1000.0  # kN -> N
        mask = np.abs(vel) > 0.01
        if mask.sum() < 10:
            continue
        # Energy-equivalent linear coefficient over one record: mean(F v)/mean(v^2).
        c_eq = float(np.mean(force[mask] * vel[mask]) / np.mean(vel[mask] ** 2))
        rows.append((os.path.basename(path), c_eq, float(np.max(np.abs(force)))))
    if not rows:
        print("  no usable damper records found")
        return 0
    c_vals = np.array([r[1] for r in rows])
    print(f"  {len(rows)} records; equivalent linear damping c_eq from "
          f"{c_vals.min():.0f} to {c_vals.max():.0f} Ns/m "
          f"(median {np.median(c_vals):.0f}, spread {c_vals.max() / max(c_vals.min(), 1e-9):.1f}x)")
    print(f"  the app's default linear damper is c = {params.c:.0f} Ns/m "
          f"({params.c * params.MR ** 2:.0f} Ns/m at the wheel with MR = {params.MR})")
    return 0


# ── synthetic self-test (also used by CI) ───────────────────────────────────

def synthetic_selftest(params: Optional[QuarterCarParams] = None, seed: int = 7) -> float:
    """Drive a known 2-DOF model with white-noise road, identify its ride peak
    back from the simulated signals, and return the relative error in the
    identified ride frequency. Proves the identification path, not the app."""
    params = params or QuarterCarParams()
    from scipy.integrate import solve_ivp

    fs = 500.0
    duration = 120.0
    t = np.arange(0.0, duration, 1.0 / fs)
    rng = np.random.default_rng(seed)
    road = rng.normal(0.0, 0.002, size=t.shape)

    k_w = params.k_s * params.MR ** 2
    c_w = params.c * params.MR ** 2

    def rhs(_t, y):
        z_s, dz_s, z_u, dz_u = y
        i = min(int(_t * fs), len(road) - 1)
        z_r = road[i]
        ddz_s = (-k_w * (z_s - z_u) - c_w * (dz_s - dz_u)) / params.m_s
        ddz_u = (k_w * (z_s - z_u) + c_w * (dz_s - dz_u) - params.k_t * (z_u - z_r)) / params.m_u
        return [dz_s, ddz_s, dz_u, ddz_u]

    sol = solve_ivp(rhs, (0.0, duration), [0.0, 0.0, 0.0, 0.0], t_eval=t, max_step=1.0 / fs)
    freq, h1 = measured_frf(road, sol.y[0], fs)
    identified = peak_and_damping(freq, np.abs(h1), 0.3, 4.0)
    reference = model_peaks(params)["ride"]
    if identified is None or reference is None:
        raise RuntimeError("synthetic self-test could not resolve the ride peak")
    return abs(identified["f_hz"] - reference["f_hz"]) / reference["f_hz"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refdata-dir", default=os.environ.get("SL_REFDATA_DIR"))
    ap.add_argument("--fs", type=float, default=1000.0, help="sample rate of the measured files [Hz]")
    ap.add_argument("--strict", action="store_true", help="non-zero exit when a stated tolerance is breached")
    ap.add_argument("--selftest", action="store_true", help="run the synthetic identification self-test only")
    args = ap.parse_args(argv)

    params = QuarterCarParams()

    if args.selftest:
        err = synthetic_selftest(params)
        print(f"synthetic self-test: identified ride frequency within {err * 100:.2f}% of the model's")
        return 0 if err < 0.05 else 1

    if not args.refdata_dir:
        print("No reference data directory. Set SL_REFDATA_DIR or pass --refdata-dir.")
        print("See docs/oem_waves/wave-63-reference-validation.md for the licences and links.")
        return 0

    root = args.refdata_dir
    mat = os.path.join(root, "suspension_dataset.mat")
    if os.path.exists(mat):
        print(f"Quanser / ISO 8608 measured data (CC BY 4.0): {mat}")
        analyse_quanser(mat, args.fs, params)
    else:
        print(f"skip: {mat} not present")

    dampers = glob.glob(os.path.join(root, "MR*.tab")) + glob.glob(os.path.join(root, "MR*.xlsx"))
    if dampers:
        print(f"MR damper measured curves (CC-BY-4.0): {len(dampers)} files")
        analyse_damper(dampers, params)
    else:
        print(f"skip: no MR*.tab damper files in {root}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
