"""Honest caveat on forward-model calibration output (wave 55).

The calibrator (frozen physics file, not changed here) fits spring rate, damping and motion ratio together
from body acceleration. On the repository's synthetic recovery check it does not recover them, and the
confidence intervals it reports do not contain the true values. This module leaves every number alone
and adds a plain-language verification status so nobody reads those intervals as proven.
Source of the numbers below: scripts/run_independent_scientific_validation.py, section 7
(true k_s 32000, c 2200, MR 1.0; fitted 30069, 4312, 1.20; reproduced in tests/test_wave55_calibration_notice.py).
"""
from typing import Any, Dict

NOT_VERIFIED = "NOT_VERIFIED"
AFFECTED = ("k_s", "c", "MR")

NOTICE = (
    "Calibration of spring rate (k_s), damping (c) and motion ratio (MR) is NOT VERIFIED. On the "
    "repository's synthetic recovery check the fitted values were 30069 N/m, 4312 Ns/m and 1.20 against true "
    "32000 N/m, 2200 Ns/m and 1.0, and the reported 95% intervals did not contain the true values. "
    "Treat these values and their intervals as unproven. identifiability_state below is the solver's own "
    "label and is not evidence of correct recovery."
)


def annotate_calibration_report(report: Dict[str, Any]) -> Dict[str, Any]:
    """Return the report with verification fields added. No existing value is changed."""
    out = dict(report)
    params = []
    for p in out.get("calibrated_parameters") or []:
        p = dict(p)
        if p.get("parameter_name") in AFFECTED:
            p["verification_status"] = NOT_VERIFIED
            p["interval_trustworthy"] = False
        params.append(p)
    if "calibrated_parameters" in out:
        out["calibrated_parameters"] = params
    out["verification_status"] = NOT_VERIFIED
    out["calibration_notice"] = NOTICE
    return out
