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
    assert prov.get("front", {}).get("source") == "assumed_tire_set", prov
    assert prov.get("rear", {}).get("source") == "assumed_tire_set", prov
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


def test_a_50_50_car_is_neutral_in_both_models():
    """The degeneracy, stated rather than discovered: one tyre set on both axles at
    equal load is neutral. /handling agrees. PR-2's compliance term is what puts
    the real understeer back, which is why 0.00 here is honest and not a bug."""
    car = dict(mass=2000.0, wheelbase=2.70, cog_dist_front=1.35)
    assert abs(_yaw_gradient(car)) < 1e-6
    assert abs(_handling_gradient(car)) < 0.1


def test_the_route_takes_its_stiffness_from_the_shared_assumption():
    """The route's numbers must come from the shared set, not from a local copy of it.

    Behaviour, not source text: the route's own builder is called and its output is compared with
    the shared function on the same request. A rear-heavy car is the case that tells the two apart,
    because the old local fallbacks were constants (120,000 and 140,000 N/rad) that ignore axle
    load, so on a car away from nominal they cannot agree with the shared set by accident.
    """
    from suspensionlab.backend.api.routes.vehicle_intelligence_routes import (
        _bicycle_params_and_provenance as route_bicycle_params,
    )

    raw = {"mass": 1500.0, "wheelbase": 2.70, "cog_dist_front": 1.08}
    p, prov = route_bicycle_params(raw, {"params": raw})
    expected = assumed_axle_stiffness(1500.0, 1.08, 2.70)

    assert p.C_alpha_front == pytest.approx(expected.front_n_per_rad, rel=1e-12)
    assert p.C_alpha_rear == pytest.approx(expected.rear_n_per_rad, rel=1e-12)
    assert abs(p.C_alpha_front - 120_000.0) > 1.0
    assert abs(p.C_alpha_rear - 140_000.0) > 1.0
    assert prov.get("front", {}).get("source") == "assumed_tire_set", prov
    assert prov.get("rear", {}).get("source") == "assumed_tire_set", prov


def test_lint_the_route_carries_no_local_tyre_fallbacks():
    """A lint, not a behaviour guard, and it is named to say so.

    It reads the route's source for the literal fallbacks the shared assumption replaced. It cannot
    prove the route uses the shared set - only the behavioural test above can - and it would pass on
    an equivalent fallback written differently. It stays because it is cheap and catches the exact
    regression that motivated the change, and it is deliberately not counted as evidence that the
    route's physics is right.
    """
    import pathlib

    src = pathlib.Path(
        "src/suspensionlab/backend/api/routes/vehicle_intelligence_routes.py"
    ).read_text()
    assert "120_000.0" not in src.split("def _bicycle_params_and_provenance")[0]
    assert 'raw.get("C_f"' not in src
    assert 'raw.get("C_r"' not in src
