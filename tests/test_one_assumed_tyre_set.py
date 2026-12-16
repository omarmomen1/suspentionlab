"""One assumed tyre set, one answer.

The defect this pins. /yaw-dynamics answered from two module constants that no
tyre model produced: the page scaled them with mass and pinned the CoG at
mid-wheelbase, and the two cancelled, so every vehicle reported the same
0.268 deg/g whatever its mass, wheelbase or weight distribution. /handling
answered from the tyre coefficient set at the car's own axle loads. The same car
therefore got two answers, and the yaw one was wrong in both directions: 22x too
high on a 50/50 car, 3x too low on a 60/40 car.

What this test asserts is what is true and checkable, not a target:

  * the yaw path's assumed stiffness is exactly the assumed tyre set evaluated
    at this car's static axle loads, and it moves with the car;
  * an assumed stiffness is labelled as an assumption and keeps the warning;
  * a supplied stiffness is never replaced;
  * the two pages agree within a band whose reason is a definition difference.
    The band is not a fit: /handling averages its gradient over 0.08 to 0.35 g
    with load transfer and the full Magic Formula shape, while the bicycle
    gradient is a static-load linearisation. Measured gaps are 16 to 20 percent
    on the two cars below. Forcing them closer would mean fitting one definition
    to the other, which is the thing this project's rules forbid.
"""
from __future__ import annotations

import math

import pytest

from suspensionlab.physics.assumed_tyre_stiffness import (
    ASSUMED_TYRE_SET_LABEL,
    assumed_axle_stiffness,
    bicycle_params_from_request,
)
from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams
from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.physics.yaw_dynamics import YawMomentAnalyzer

# Two front-heavy cars, the shapes where the gradient is well conditioned. A
# 50/50 car on one tyre set is neutral by construction in both models, so it
# cannot discriminate anything and is not used as a check.
CAR_60_40 = dict(mass=1500.0, wheelbase=2.70, cog_dist_front=1.08)
CAR_54_46 = dict(mass=1650.0, wheelbase=2.70, cog_dist_front=1.242)

#: The number the page produced for every car before this change.
OLD_CONSTANT_GRADIENT = 0.268

#: Definition-difference band, see the module docstring. Measured: 20% and 16%.
DEFINITION_BAND = 0.35


def _bicycle_params_and_provenance(raw: dict, request_data: dict):
    """The same call the /intelligence/yaw and /yaw/transient routes make."""
    return bicycle_params_from_request(
        raw, estimated=bool(request_data.get("params_estimated", False))
    )


def _request(car: dict) -> dict:
    """The body the yaw page sends once it stops estimating stiffness itself."""
    return {
        "params": {
            "mass": car["mass"],
            "wheelbase": car["wheelbase"],
            "cog_dist_front": car["cog_dist_front"],
        },
        "params_estimated": True,
    }


def _yaw_gradient(car: dict) -> float:
    p, _ = _bicycle_params_and_provenance(_request(car)["params"], _request(car))
    return YawMomentAnalyzer(p).understeer_gradient()


def _handling_gradient(car: dict) -> float:
    hp = HandlingParams(
        m=car["mass"],
        m_s=car["mass"] - 160.0,
        m_uf=80.0,
        m_ur=80.0,
        a=car["cog_dist_front"],
        b=car["wheelbase"] - car["cog_dist_front"],
    )
    return compute_handling_diagram(hp, speed_kph=100.0, max_ay_g=1.3)["kus_linear_deg_per_g"]


def test_yaw_path_answers_from_the_assumed_tyre_set_at_this_cars_axle_loads():
    for car in (CAR_60_40, CAR_54_46):
        p, _ = _bicycle_params_and_provenance(_request(car)["params"], _request(car))
        expected = assumed_axle_stiffness(car["mass"], car["cog_dist_front"], car["wheelbase"])
        assert p.C_alpha_front == pytest.approx(expected.front_n_per_rad, rel=1e-12)
        assert p.C_alpha_rear == pytest.approx(expected.rear_n_per_rad, rel=1e-12)


def test_the_gradient_moves_with_the_car():
    """The old page gave every vehicle the same number. It must not."""
    a = _yaw_gradient(CAR_60_40)
    b = _yaw_gradient(CAR_54_46)
    assert abs(a - b) > 0.1, (a, b)
    assert abs(a - OLD_CONSTANT_GRADIENT) > 0.05, a
    assert abs(b - OLD_CONSTANT_GRADIENT) > 0.02, b


def test_the_assumed_set_moves_with_the_tyre_coefficients():
    """It is the tyre set that answers, not a constant wearing a label."""
    soft = TireCoeffs(pKy1=10.0)
    stiff = TireCoeffs(pKy1=15.0)
    car = CAR_60_40
    soft_set = assumed_axle_stiffness(car["mass"], car["cog_dist_front"], car["wheelbase"], soft)
    stiff_set = assumed_axle_stiffness(car["mass"], car["cog_dist_front"], car["wheelbase"], stiff)
    assert soft_set.front_n_per_rad < stiff_set.front_n_per_rad * 0.8


def test_an_assumed_stiffness_is_labelled_and_keeps_the_warning():
    _, prov = _bicycle_params_and_provenance(_request(CAR_60_40)["params"], _request(CAR_60_40))
    assert prov["front"]["source"] == "assumed_tire_set"
    assert prov["rear"]["source"] == "assumed_tire_set"
    assert prov["is_generic"] is True
    assert prov["warning"], "an assumed tyre set must still warn the user"
    assert ASSUMED_TYRE_SET_LABEL in prov["front"]["label"]
    assert "N" in prov["front"]["label"], "the label names the axle load it was evaluated at"


def test_a_supplied_stiffness_is_never_replaced():
    params = {
        "mass": 1500.0,
        "wheelbase": 2.70,
        "cog_dist_front": 1.08,
        "C_alpha_front": 88000.0,
        "C_alpha_rear": 96000.0,
    }
    p, prov = _bicycle_params_and_provenance(params, {"params": params})
    assert p.C_alpha_front == 88000.0
    assert p.C_alpha_rear == 96000.0
    assert prov["front"]["source"] == "user"


def test_an_estimate_the_caller_scaled_itself_is_replaced():
    """`params_estimated` means "not my data", so the server owns the assumption."""
    params = {
        "mass": 1500.0,
        "wheelbase": 2.70,
        "cog_dist_front": 1.08,
        "C_alpha_front": 225000.0,
        "C_alpha_rear": 262500.0,
    }
    p, prov = _bicycle_params_and_provenance(params, {"params": params, "params_estimated": True})
    expected = assumed_axle_stiffness(1500.0, 1.08, 2.70)
    assert p.C_alpha_front == pytest.approx(expected.front_n_per_rad, rel=1e-12)
    assert prov["front"]["source"] == "assumed_tire_set"


def test_the_two_pages_agree_within_the_definition_band():
    for car in (CAR_60_40, CAR_54_46):
        yaw = _yaw_gradient(car)
        handling = _handling_gradient(car)
        gap = abs(yaw - handling) / abs(handling)
        assert gap < DEFINITION_BAND, (car, yaw, handling, gap)


def test_a_50_50_car_is_neutral_on_tyres_alone():
    """The degeneracy, stated rather than discovered: one tyre set on both axles at
    equal load is neutral on the tyre-and-geometry part. Both models agree on that,
    which is why the assumed set is honest here and not a bug. Steer compliance is
    what puts the real understeer back, and it is asserted in
    tests/test_steer_compliance_term.py."""
    car = dict(mass=2000.0, wheelbase=2.70, cog_dist_front=1.35)
    p, _ = _bicycle_params_and_provenance(_request(car)["params"], _request(car))
    p.steer_compliance_deg_per_kn = 0.0
    assert abs(YawMomentAnalyzer(p).understeer_gradient()) < 1e-6
    hp = HandlingParams(
        m=car["mass"], m_s=car["mass"] - 160.0, m_uf=80.0, m_ur=80.0,
        a=car["cog_dist_front"], b=car["wheelbase"] - car["cog_dist_front"],
        steer_compliance_deg_per_kn=0.0,
    )
    assert abs(compute_handling_diagram(hp, speed_kph=100.0, max_ay_g=1.3)["kus_linear_deg_per_g"]) < 0.1


def test_the_route_uses_the_shared_assumption():
    """The routes must go through the one assumption, not their own fallbacks."""
    import pathlib

    src = pathlib.Path(
        "src/suspensionlab/backend/api/routes/vehicle_intelligence_routes.py"
    ).read_text()
    assert "bicycle_params_from_request" in src
    assert 'raw.get("C_f", raw.get("C_alpha_front", 120_000.0))' not in src
    assert 'raw.get("C_r", raw.get("C_alpha_rear", 140_000.0))' not in src
