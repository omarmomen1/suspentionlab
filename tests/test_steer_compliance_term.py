"""The steer-compliance term: where it comes from, and what it does not explain.

The model without it reports the tyre-and-geometry part of the understeer
gradient only. On a real car the front wheels also steer when the front axle
pushes sideways, and that steer is linear in lateral acceleration, so it adds a
constant to the gradient.

The constant is NOT fitted to any measured car. It is the top of the published
class-typical range, 0.02 to 0.08 deg/kN, which is also the value this repo
already carries in ElastokinematicBushingTensor. These tests pin three things:

  * the term is exactly coefficient x front axle load, on both pages;
  * a coefficient of 0.0 reproduces the model without it, to the digit, so the
    term is separable rather than folded in;
  * the term is labelled as an assumption wherever it reaches a number, and its
    size is recorded against the three measured cars so the part it does NOT
    explain is visible rather than absorbed.
"""
from __future__ import annotations

import pytest

from suspensionlab.backend.api.routes.simulate.handling import (
    _DIAGRAM_AFFECTS,
    _assumption_notices,
)
from suspensionlab.physics.assumed_tyre_stiffness import bicycle_params_from_request
from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams
from suspensionlab.physics.steer_compliance import (
    DEFAULT_STEER_COMPLIANCE_DEG_PER_KN,
    compliance_understeer_deg_per_g,
)
from suspensionlab.physics.yaw_dynamics import YawMomentAnalyzer

CARS = {
    "1500 kg 60/40": dict(mass=1500.0, wheelbase=2.70, cog_dist_front=1.08),
    "1650 kg 54/46": dict(mass=1650.0, wheelbase=2.70, cog_dist_front=1.242),
    "2000 kg 50/50": dict(mass=2000.0, wheelbase=2.70, cog_dist_front=1.35),
}

#: The measured understeer gradients the validation lane reported, and what the
#: app gave on its own tyre set. These are a CHECK on the term, not a target: the
#: term's value comes from the published range, and if it leaves a residual the
#: residual is reported rather than closed.
MEASURED = {
    "IONIQ 5 (KIT)": dict(app_tyre_only=-0.23, measured=1.33),
    "Giulia (own tyre set)": dict(app_tyre_only=0.197, measured=2.216),
}


def _handling(car: dict, coefficient: float) -> dict:
    hp = HandlingParams(
        m=car["mass"], m_s=car["mass"] - 160.0, m_uf=80.0, m_ur=80.0,
        a=car["cog_dist_front"], b=car["wheelbase"] - car["cog_dist_front"],
        steer_compliance_deg_per_kn=coefficient,
    )
    return compute_handling_diagram(hp, speed_kph=100.0, max_ay_g=1.3)


def _yaw(car: dict, coefficient: float) -> YawMomentAnalyzer:
    raw = {"mass": car["mass"], "wheelbase": car["wheelbase"], "cog_dist_front": car["cog_dist_front"]}
    p, _ = bicycle_params_from_request(raw, estimated=True)
    p.steer_compliance_deg_per_kn = coefficient
    return YawMomentAnalyzer(p)


def test_the_term_is_the_coefficient_times_the_front_axle_load():
    for car in CARS.values():
        term = compliance_understeer_deg_per_g(
            car["mass"], car["cog_dist_front"], car["wheelbase"]
        )
        expected = DEFAULT_STEER_COMPLIANCE_DEG_PER_KN * (
            car["mass"] * 9.81 * (car["wheelbase"] - car["cog_dist_front"]) / car["wheelbase"]
        ) / 1000.0
        assert term.deg_per_g == pytest.approx(expected, rel=1e-12)
        assert 0.6 < term.deg_per_g < 0.85


def test_zero_coefficient_reproduces_the_model_without_the_term():
    for car in CARS.values():
        without = _handling(car, 0.0)["kus_linear_deg_per_g"]
        with_term = _handling(car, DEFAULT_STEER_COMPLIANCE_DEG_PER_KN)["kus_linear_deg_per_g"]
        term = compliance_understeer_deg_per_g(
            car["mass"], car["cog_dist_front"], car["wheelbase"]
        ).deg_per_g
        # the payload rounds the headline to three decimals, so compare at that precision
        assert with_term == pytest.approx(without + term, abs=2e-3)

        yaw_without = _yaw(car, 0.0).understeer_gradient()
        yaw_with = _yaw(car, DEFAULT_STEER_COMPLIANCE_DEG_PER_KN).understeer_gradient()
        assert yaw_with == pytest.approx(yaw_without + term, abs=1e-9)


def test_both_pages_add_the_same_term():
    for car in CARS.values():
        term = compliance_understeer_deg_per_g(
            car["mass"], car["cog_dist_front"], car["wheelbase"]
        ).deg_per_g
        assert _yaw(car, DEFAULT_STEER_COMPLIANCE_DEG_PER_KN).compliance_understeer() == pytest.approx(term, rel=1e-12)
        assert _handling(car, DEFAULT_STEER_COMPLIANCE_DEG_PER_KN)["understeer_compliance"]["deg_per_g"] == pytest.approx(term, abs=1e-4)


def test_a_car_that_is_neutral_on_tyres_understeers_on_compliance():
    car = CARS["2000 kg 50/50"]
    assert abs(_yaw(car, 0.0).understeer_gradient()) < 1e-6
    total = _yaw(car, DEFAULT_STEER_COMPLIANCE_DEG_PER_KN).understeer_gradient()
    assert total > 0.7


def test_the_term_carries_its_basis_and_the_rear_omission():
    term = compliance_understeer_deg_per_g(1500.0, 1.08, 2.70)
    assert "Reimpell" in term.basis and "0.02 to 0.08" in term.basis
    assert "Rear steer compliance is not included" in term.note
    assert term.source == "assumed_published_range"


def test_the_handling_response_names_the_assumption_and_what_it_moves():
    notices = _assumption_notices(
        {"m": 1500.0, "m_uf": 80.0, "m_ur": 80.0, "K_wheel_f": 30000.0,
         "K_wheel_r": 30000.0, "tire_coeffs": {"pKy1": 15.0}},
        _DIAGRAM_AFFECTS,
    )
    steer = [n for n in notices if n.code == "STEER_COMPLIANCE_ASSUMED"]
    assert len(steer) == 1
    assert steer[0].assumed_value == DEFAULT_STEER_COMPLIANCE_DEG_PER_KN
    assert "K&C" in steer[0].message or "class-typical" in steer[0].message
    assert "kus_linear_deg_per_g" in steer[0].affects
    assert "understeer_compliance" in steer[0].affects

    # a caller that supplies the coefficient gets no notice
    supplied = _assumption_notices(
        {"m": 1500.0, "m_uf": 80.0, "m_ur": 80.0, "K_wheel_f": 30000.0,
         "K_wheel_r": 30000.0, "tire_coeffs": {"pKy1": 15.0},
         "steer_compliance_deg_per_kn": 0.05},
        _DIAGRAM_AFFECTS,
    )
    assert not [n for n in supplied if n.code == "STEER_COMPLIANCE_ASSUMED"]


def test_the_term_explains_about_half_of_the_measured_gap_and_the_rest_is_recorded():
    """Not a target. The term is what the published range says; this records what
    is left, so the residual is visible instead of being absorbed by a coefficient
    nobody can defend."""
    term = compliance_understeer_deg_per_g(1500.0, 1.08, 2.70).deg_per_g
    rows = []
    for name, values in MEASURED.items():
        gap = values["measured"] - values["app_tyre_only"]
        rows.append((name, gap, gap - term))
        assert gap > term, f"{name}: the term cannot cover the gap; if it did, the basis is wrong"
        assert (gap - term) > 0.5, f"{name}: residual smaller than expected, re-check the basis"
    # The finding, in numbers: the published term covers 0.71 of a 1.56 and a 2.02 gap.
    assert rows[0][1] == pytest.approx(1.56, abs=1e-6)
    assert rows[1][1] == pytest.approx(2.019, abs=1e-6)
