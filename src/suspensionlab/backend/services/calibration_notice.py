"""Verification status on forward-model calibration output (wave 55, revised in wave 56).

Wave 56 fixed the calibrator (see docs/oem_waves/wave-56-calibration-fix.md). What is proven and what is not:
  * With a MEASURED excitation channel (road_input, z_r or rh_fl), wheel rate k_w = k_s * MR^2 and damping c
    are recovered on synthetic data and the reported 95% intervals contain the true values
    (tests/test_wave56_calibration_recovery.py).
  * MR cannot be identified from body motion: only k_w enters the equations. MR is held at its nominal value
    and k_s is conditional on that MR.
  * Without a measured excitation channel the road is rebuilt from the fitted signal. That is circular,
    nothing is proven, and the status stays NOT_VERIFIED.
"""
from typing import Any, Dict

NOT_VERIFIED = "NOT_VERIFIED"
VERIFIED_SYNTHETIC = "VERIFIED_ON_SYNTHETIC_RECOVERY"
NOT_IDENTIFIABLE = "NOT_IDENTIFIABLE_FROM_SIGNAL"
CONDITIONAL_ON_MR = "CONDITIONAL_ON_NOMINAL_MR"

NOTICE_RECONSTRUCTED = (
    "Calibration is NOT VERIFIED. No measured road or ride-height channel was supplied, so the road input was "
    "rebuilt from the same signal being fitted. Spring, damping and wheel-rate values and their intervals are "
    "unproven. Supply a road_input, z_r or rh_fl channel."
)
NOTICE_MEASURED = (
    "Wheel rate (k_w = k_s x MR^2) and damping (c) were recovered on synthetic data with a measured excitation "
    "channel, and their 95% intervals contained the true values. This is a synthetic check, not a track "
    "validation. Motion ratio (MR) cannot be identified from body motion and is held at its nominal value; k_s "
    "is only valid for that MR. Interval width covers noise and a 1% numerical floor, not a wrong unsprung mass "
    "or tyre rate."
)


def _excitation_measured(report: Dict[str, Any]) -> bool:
    prov = ((report.get("validity") or {}).get("data_provenance")) or {}
    return prov.get("excitation_source") == "measured"


def annotate_calibration_report(report: Dict[str, Any]) -> Dict[str, Any]:
    """Return the report with verification fields added. No existing value is changed."""
    out = dict(report)
    measured = _excitation_measured(out)
    params = []
    for p in out.get("calibrated_parameters") or []:
        p = dict(p)
        name = p.get("parameter_name")
        if name in ("k_s", "c", "MR", "k_w"):
            if not measured:
                p["verification_status"] = NOT_VERIFIED
                p["interval_trustworthy"] = False
            elif name == "MR":
                p["verification_status"] = NOT_IDENTIFIABLE
                p["interval_trustworthy"] = False
            elif name == "k_s":
                p["verification_status"] = CONDITIONAL_ON_MR
                p["interval_trustworthy"] = False
            else:
                p["verification_status"] = VERIFIED_SYNTHETIC
                p["interval_trustworthy"] = True
        params.append(p)
    if "calibrated_parameters" in out:
        out["calibrated_parameters"] = params
    out["verification_status"] = VERIFIED_SYNTHETIC if measured else NOT_VERIFIED
    out["calibration_notice"] = NOTICE_MEASURED if measured else NOTICE_RECONSTRUCTED
    return out
