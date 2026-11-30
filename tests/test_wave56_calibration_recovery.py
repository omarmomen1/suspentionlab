"""Wave 56: synthetic recovery of k_w and c with measured excitation; honest handling otherwise."""
import numpy as np
import pytest

from suspensionlab.backend.services.calibration_notice import (
    NOT_VERIFIED, VERIFIED_SYNTHETIC, annotate_calibration_report)
from suspensionlab.physics.parameter_identification import (
    identify_suspension_parameters, simulate_quarter_car_response)

CASES = [  # k_s, c, MR, nominal, noise fraction of signal std, seed
    (32000.0, 2200.0, 1.0, {"k_s": 22000.0, "c": 1600.0, "MR": 1.0}, 0.00, 0),
    (32000.0, 2200.0, 1.0, {"k_s": 22000.0, "c": 1600.0, "MR": 0.85}, 0.02, 1),
    (45000.0, 3000.0, 0.9, {"k_s": 25000.0, "c": 2050.0, "MR": 0.9}, 0.02, 2),
    (20000.0, 1500.0, 0.8, {"k_s": 25000.0, "c": 2050.0, "MR": 0.85}, 0.05, 3),
]


def _fit(ks, c, mr, nom, noise, seed, with_road=True):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 2.5, 120)
    road = 0.015 * np.sin(2 * np.pi * 1.5 * t) + 0.004 * np.sin(2 * np.pi * 6.3 * t)
    a, _ = simulate_quarter_car_response(m_s=300.0, k_s=ks, c=c, k_t=200000.0, MR=mr, t_eval=t,
                                         road_input=road, m_u=35.0)
    g = a / 9.81
    g = g + noise * np.std(g) * rng.standard_normal(len(g))
    tel = {"vert_g": g, "time": t}
    if with_road:
        tel["road_input"] = road
    return identify_suspension_parameters(tel, nominal_params=nom).to_dict()


@pytest.mark.parametrize("ks,c,mr,nom,noise,seed", CASES)
def test_true_values_inside_interval_and_near_truth(ks, c, mr, nom, noise, seed):
    params = {p["parameter_name"]: p for p in _fit(ks, c, mr, nom, noise, seed)["calibrated_parameters"]}
    for name, true in (("k_w", ks * mr * mr), ("c", c)):
        p = params[name]
        assert p["ci_95_lower"] <= true <= p["ci_95_upper"], (name, true, p)
        assert abs(p["calibrated_value"] - true) / true < 0.03, (name, true, p["calibrated_value"])


def test_mr_reported_as_not_identifiable_and_held_at_nominal():
    params = {p["parameter_name"]: p for p in _fit(*CASES[1])["calibrated_parameters"]}
    mr = params["MR"]
    assert mr["is_identifiable"] is False
    assert mr["calibrated_value"] == mr["nominal_value"] == 0.85


def test_measured_excitation_is_marked_verified_synthetic_only():
    out = annotate_calibration_report(_fit(*CASES[0]))
    assert out["verification_status"] == VERIFIED_SYNTHETIC
    by = {p["parameter_name"]: p for p in out["calibrated_parameters"]}
    assert by["c"]["interval_trustworthy"] and by["k_w"]["interval_trustworthy"]
    assert not by["MR"]["interval_trustworthy"] and not by["k_s"]["interval_trustworthy"]
    assert "not a track validation" in out["calibration_notice"]


def test_reconstructed_excitation_stays_not_verified():
    out = annotate_calibration_report(_fit(*CASES[0], with_road=False))
    assert out["verification_status"] == NOT_VERIFIED
    assert all(not p["interval_trustworthy"] for p in out["calibrated_parameters"]
               if p["parameter_name"] in ("k_s", "c", "MR", "k_w"))
    assert out["validity"]["data_provenance"]["excitation_source"] == "reconstructed_from_output"
