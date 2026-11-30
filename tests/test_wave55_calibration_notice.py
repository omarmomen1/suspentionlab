"""Wave 55: calibration output carries an honest NOT_VERIFIED status; numbers are untouched."""
import copy
import functools

import numpy as np

from suspensionlab.backend.services.calibration_notice import NOT_VERIFIED, annotate_calibration_report  # wave 56 revised
from suspensionlab.physics.parameter_identification import (
    identify_suspension_parameters,
    simulate_quarter_car_response,
)


@functools.lru_cache(maxsize=1)
def _cached():
    t = np.linspace(0, 2.5, 120)
    road = 0.015 * np.sin(2 * np.pi * 1.5 * t)
    a, _ = simulate_quarter_car_response(m_s=300.0, k_s=32000.0, c=2200.0, k_t=200000.0, MR=1.0,
                                         t_eval=t, road_input=road, m_u=40.0)
    return identify_suspension_parameters({"vert_g": a / 9.81, "time": t},
                                          nominal_params={"k_s": 22000.0, "c": 1600.0, "MR": 1.0}).to_dict()


def _report():
    return copy.deepcopy(_cached())


def test_annotation_adds_status_and_changes_no_number():
    raw = _report()
    out = annotate_calibration_report(raw)
    assert out["verification_status"] == NOT_VERIFIED
    assert "NOT VERIFIED" in out["calibration_notice"]
    for before, after in zip(raw["calibrated_parameters"], out["calibrated_parameters"]):
        for key, value in before.items():
            assert after[key] == value, key
        assert after["verification_status"] == NOT_VERIFIED
        assert after["interval_trustworthy"] is False
    assert out["residual_reduction_pct"] == raw["residual_reduction_pct"]


def test_the_stated_failure_is_real():
    """The notice quotes the synthetic check. If the calibrator is ever fixed this test fails on purpose,
    which is the signal to remove the notice."""
    params = {p["parameter_name"]: p for p in _report()["calibrated_parameters"]}
    c = params["c"]
    assert not (c["ci_95_lower"] <= 2200.0 <= c["ci_95_upper"])
    assert abs(c["calibrated_value"] - 2200.0) > 500.0


def test_unrelated_parameters_untouched():
    out = annotate_calibration_report({"calibrated_parameters": [{"parameter_name": "m_s", "calibrated_value": 300.0}]})
    assert "verification_status" not in out["calibrated_parameters"][0]
