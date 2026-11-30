#!/usr/bin/env python3
"""Method validation: steady-state bicycle model with an understeer gradient, fitted on one file and
tested on another file it has not seen. Uses only measured channels; no vehicle parameter is assumed.

    delta = L * (r / Vx) + K * (r * Vx)      (r yaw rate, Vx forward speed, delta road wheel angle)
    r_pred = Vx * delta / (L + K * Vx**2)

L is an effective wheelbase and K an understeer gradient, both FITTED. This checks the method on a
road car in its linear range. It does not test this repository's solver and says nothing about GT3 cars.
"""
import argparse
import csv
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from labels import SCOPE_LABEL, SHARE_ALIKE_NOTE, SOURCE_LABEL  # noqa: E402
from metrics import bias, r_squared, rmse  # noqa: E402

MIN_SPEED = 10.0      # m/s, the bicycle model is ill-posed near standstill
MAX_AY = 4.0          # m/s^2, linear range only; the model has no tyre saturation
MAX_YAW_ACCEL = 0.15  # rad/s^2, keeps quasi-steady samples only
MIN_YAW = 0.03        # rad/s, avoids dividing by noise on straights


def load(path):
    rows = []
    with open(path, newline="") as f:
        lines = (ln for ln in f if not ln.startswith("#"))
        for r in csv.DictReader(lines):
            rows.append(r)
    col = lambda k: np.array([float(r[k]) for r in rows])  # noqa: E731
    return {k: col(k) for k in ("t_s", "Vx_mps", "yawRate_radps", "roadWheelAngle_rad", "ayCG_mps2")}


def select(d):
    t, vx, r, dl, ay = d["t_s"], d["Vx_mps"], d["yawRate_radps"], d["roadWheelAngle_rad"], d["ayCG_mps2"]
    r_dot = np.gradient(r, t)
    m = (vx > MIN_SPEED) & (np.abs(ay) < MAX_AY) & (np.abs(r_dot) < MAX_YAW_ACCEL) & (np.abs(r) > MIN_YAW)
    return m


def fit(d, m):
    vx, r, dl = d["Vx_mps"][m], d["yawRate_radps"][m], d["roadWheelAngle_rad"][m]
    X = np.column_stack([r / vx, r * vx])
    (L, K), *_ = np.linalg.lstsq(X, dl, rcond=None)
    return float(L), float(K)


def predict(d, m, L, K):
    vx, dl = d["Vx_mps"][m], d["roadWheelAngle_rad"][m]
    return vx * dl / (L + K * vx ** 2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fit-file", required=True)
    ap.add_argument("--test-file", required=True)
    ap.add_argument("--out", type=pathlib.Path, help="optional JSON result path (keep it outside the repo)")
    a = ap.parse_args()
    print(SCOPE_LABEL); print(SOURCE_LABEL); print(SHARE_ALIKE_NOTE)
    fit_d, test_d = load(a.fit_file), load(a.test_file)
    mf, mt = select(fit_d), select(test_d)
    if mf.sum() < 200 or mt.sum() < 200:
        print(f"Too few usable samples (fit {int(mf.sum())}, test {int(mt.sum())}); not reporting.", file=sys.stderr)
        return 3
    L, K = fit(fit_d, mf)
    meas_f, pred_f = fit_d["yawRate_radps"][mf], predict(fit_d, mf, L, K)
    meas_t, pred_t = test_d["yawRate_radps"][mt], predict(test_d, mt, L, K)
    res = {
        "scope": SCOPE_LABEL, "source": SOURCE_LABEL,
        "fitted": {"effective_wheelbase_m": L, "understeer_gradient_s2_per_m": K},
        "selection": {"min_speed_mps": MIN_SPEED, "max_ay_mps2": MAX_AY, "max_yaw_accel": MAX_YAW_ACCEL, "min_yaw_radps": MIN_YAW},
        "fit_file": {"samples": int(mf.sum()), "rmse_radps": rmse(meas_f, pred_f), "bias_radps": bias(meas_f, pred_f), "r2": r_squared(meas_f, pred_f)},
        "holdout_file": {"samples": int(mt.sum()), "rmse_radps": rmse(meas_t, pred_t), "bias_radps": bias(meas_t, pred_t), "r2": r_squared(meas_t, pred_t)},
        "baseline_zero_model_holdout_rmse_radps": rmse(meas_t, [0.0] * len(meas_t)),
    }
    print(json.dumps(res, indent=1))
    if a.out:
        a.out.write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
