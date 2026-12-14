"""Nobody may start relying on `yawAngle_rad` without seeing that it disagrees with the gyro.

Measured on the Stanford VW Golf CSV (Nov2023/2023-11.csv, the file the phase 3 producers expect):

    corr(d(yawAngle_rad)/dt, yawRate_radps) = -0.010
    integral of yawRate over the 111.52 s lap = 6.36 rad (about one lap, as it should be)
    yawAngle_rad itself accumulates 0.08 rad over the same lap

So the yaw-angle channel is not a heading that integrates the yaw-rate channel, and heading cannot be
reconstructed from it. Two places already read it as a heading: `src/suspensionlab/validation/
blind_prediction.py` takes it as the initial heading, and `scripts/run_phase3b_expansion_validation.py`
uses `psi_meas` for its trajectory check. Neither is changed here, because the correct value is not
known yet; what this file guarantees is that a third consumer cannot appear quietly.

The first test pins the disagreement that is measured to be there rather than asserting that the
channel is good. It is green on the data we have and goes red the day the data or our parsing of it
changes, which is what a guard is for: a test that is red whenever the dataset is present would be
red forever on every machine that has the data, and a permanently red test teaches people to ignore
red. It skips with a stated reason when the dataset is absent, as CI never has it.
"""
from __future__ import annotations

import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSV = ROOT / "data" / "external" / "stanford_vw_golf_thunderhill_2023_11.csv"

# Every file that currently mentions the channel. Adding one is a decision, not a detail: read the
# docstring above first. Removing one is fine and needs no argument.
KNOWN_CONSUMERS = {
    "scripts/run_phase3b_expansion_validation.py",
    "scripts/run_phase3c1_integrity_audit.py",
    "scripts/run_phase3c_multimaneuver_validation.py",
    "scripts/run_phase3d_baseline_comparison.py",
    "scripts/run_phase3e_blind_validation.py",
    "scripts/run_phase3f_validation.py",
    "scripts/run_phase3g1_audit.py",
    "scripts/run_phase3g_audit.py",
    "scripts/run_phase3h1_audit.py",
    "scripts/run_phase3h21_audit.py",
    "scripts/run_phase3h22_audit.py",
    "scripts/run_phase3h2_audit.py",
    "scripts/run_phase3h3_audit.py",
    "scripts/run_phase3h41_audit.py",
    "scripts/run_phase3h42_audit.py",
    "scripts/run_phase3h43_audit.py",
    "scripts/run_phase3h4_audit.py",
    "scripts/run_phase3h_forensic.py",
    "src/suspensionlab/backend/services/phase3o_case_service.py",
    "src/suspensionlab/backend/services/phase3p_case_service.py",
    "src/suspensionlab/validation/blind_prediction.py",
    "src/suspensionlab/validation/schema.py",
}


def test_yaw_angle_channel_agrees_with_the_gyro():
    if not CSV.exists():
        pytest.skip(f"dataset not found: {CSV} (never committed; see scripts/validation/fetch_stanford_thunderhill.py)")
    import numpy as np
    import pandas as pd

    d = pd.read_csv(CSV, comment="#")
    dt = float(np.median(np.diff(d["t_s"].to_numpy())))
    yaw_rate = d["yawRate_radps"].to_numpy()
    yaw_angle = d["yawAngle_rad"].to_numpy()
    corr = float(np.corrcoef(np.gradient(yaw_angle, dt), yaw_rate)[0, 1])
    integrated = float(np.trapezoid(yaw_rate, dx=dt))
    accumulated = float(yaw_angle[-1] - yaw_angle[0])
    # Measured on Nov2023/2023-11.csv: corr -0.010, integrated 6.36 rad, accumulated 0.08 rad.
    # A consistent heading channel would show corr near 1 and an accumulated angle matching the
    # integral; the bounds below are the widest that still separate "the channel disagrees with the
    # gyro" from "the channel is a heading". If this starts failing, the data or our parsing moved,
    # and every consumer in KNOWN_CONSUMERS has to be re-read before anything is built on it.
    assert corr < 0.5, (
        f"yawAngle_rad now tracks yawRate_radps: corr(d(yawAngle)/dt, yawRate) = {corr:.3f}. "
        "That is a change in the channel or in how it is parsed. Re-read every consumer in "
        "KNOWN_CONSUMERS before anything else is built on it, then update this bound."
    )
    assert abs(integrated - accumulated) > 1.0, (
        f"integrated yaw rate = {integrated:.2f} rad and yawAngle_rad accumulates {accumulated:.2f} rad: "
        "they now agree, which the channel did not do before. Re-read KNOWN_CONSUMERS."
    )


def test_no_new_consumer_of_yaw_angle():
    found = set()
    for base in ("src", "scripts"):
        for path in (ROOT / base).rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            if "yawAngle_rad" in path.read_text(encoding="utf-8", errors="ignore"):
                found.add(str(path.relative_to(ROOT)))
    added = sorted(found - KNOWN_CONSUMERS)
    assert not added, (
        "new consumer(s) of yawAngle_rad: " + ", ".join(added) +
        ". That channel disagrees with yawRate_radps (corr -0.010) and is not a heading; "
        "add the file to KNOWN_CONSUMERS only after deciding what the correct heading source is."
    )
