"""The handling model holds a wheel rate, says so, and converts in exactly one place.

`K_spring_f` was a rate at the spring seat in the page and a rate at the wheel in the model,
which is how a 30000 N/m seat rate came to be used as a wheel rate. The field is now
`K_wheel_f`, the old keyword is an alias with the same meaning, and a caller holding a seat
rate converts through `HandlingParams.from_seat_rate` and nowhere else.
"""
import pytest

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams


def _car(**kwargs):
    return HandlingParams(m=1200.0, h_cg=0.40, tw_f=1.6, tw_r=1.6, K_arb_f=20000.0, K_arb_r=10000.0, **kwargs)


def test_the_old_keyword_still_works_and_means_the_wheel_rate():
    old_style = HandlingParams(K_spring_f=45000.0, K_spring_r=38000.0)
    new_style = HandlingParams(K_wheel_f=45000.0, K_wheel_r=38000.0)
    assert old_style.K_wheel_f == 45000.0
    assert old_style.K_wheel_r == 38000.0
    assert (old_style.K_wheel_f, old_style.K_wheel_r) == (new_style.K_wheel_f, new_style.K_wheel_r)
    assert old_style.roll_dist == pytest.approx(new_style.roll_dist, abs=1e-12)


def test_from_seat_rate_applies_the_motion_ratio_squared():
    car = HandlingParams.from_seat_rate(30000.0, 0.7, 30000.0, 0.7)
    assert car.K_wheel_f == pytest.approx(30000.0 * 0.49, rel=1e-12)
    assert car.K_wheel_r == pytest.approx(30000.0 * 0.49, rel=1e-12)


def test_from_seat_rate_requires_both_rates_and_both_ratios():
    with pytest.raises(TypeError):
        HandlingParams.from_seat_rate(30000.0, 0.7, 30000.0)  # type: ignore[call-arg]


def test_the_same_car_gives_the_same_numbers_through_either_path():
    """A seat rate of 30000 N/m at MR 0.70 is a wheel rate of 14700 N/m. Both paths must
    produce one car: same roll split, same understeer gradient, same peak grip."""
    from_seat = HandlingParams.from_seat_rate(
        30000.0, 0.7, 30000.0, 0.7,
        m=1200.0, h_cg=0.40, tw_f=1.6, tw_r=1.6, K_arb_f=20000.0, K_arb_r=10000.0,
    )
    from_wheel = _car(K_wheel_f=30000.0 * 0.49, K_wheel_r=30000.0 * 0.49)

    assert from_seat.roll_dist == pytest.approx(from_wheel.roll_dist, abs=1e-12)

    a = compute_handling_diagram(from_seat, speed_kph=100.0, max_ay_g=1.30)
    b = compute_handling_diagram(from_wheel, speed_kph=100.0, max_ay_g=1.30)
    assert a["kus_linear_deg_per_g"] == pytest.approx(b["kus_linear_deg_per_g"], abs=1e-12)
    assert a["ay_peak_g"] == pytest.approx(b["ay_peak_g"], abs=1e-12)
    assert a["limiting_axle"] == b["limiting_axle"]


def test_a_wheel_rate_car_is_unchanged_from_before_the_rename():
    """The default car still means what it meant: 30000 N/m at the wheel, split 54.68% front.

    The split is statics, not a recorded output. K_phi = 0.5·K_wheel·tw² + K_arb:
    front 0.5·30000·1.6² + 20000 = 58400 N·m/rad, rear 0.5·30000·1.6² + 10000 = 48400,
    and 58400 / (58400 + 48400) = 0.54682. A rename that moved the meaning would
    move this number.
    """
    car = HandlingParams()
    assert car.K_wheel_f == 30000.0
    assert car.roll_dist == pytest.approx(0.5468, abs=5e-5)


def test_the_route_converts_a_seat_rate_through_the_constructor():
    """A request that sends a seat rate and its motion ratio lands on the wheel rate the
    constructor produces, not on a number the caller worked out itself."""
    from suspensionlab.backend.api.routes.simulate.handling import _build_params_obj

    p = _build_params_obj({"spring_seat_rate_f": 30000.0, "MR_f": 0.7,
                           "spring_seat_rate_r": 30000.0, "MR_r": 0.7})
    assert p.K_wheel_f == pytest.approx(30000.0 * 0.49, rel=1e-12)
    assert p.K_wheel_r == pytest.approx(30000.0 * 0.49, rel=1e-12)


def test_the_route_refuses_a_seat_rate_without_its_motion_ratio():
    from fastapi import HTTPException

    from suspensionlab.backend.api.routes.simulate.handling import _build_params_obj

    with pytest.raises(HTTPException) as raised:
        _build_params_obj({"spring_seat_rate_f": 30000.0, "spring_seat_rate_r": 30000.0})
    assert raised.value.status_code == 422


def test_a_wheel_rate_request_still_works_and_is_not_converted():
    from suspensionlab.backend.api.routes.simulate.handling import _build_params_obj

    p = _build_params_obj({"K_wheel_f": 45000.0, "K_wheel_r": 52000.0})
    assert (p.K_wheel_f, p.K_wheel_r) == (45000.0, 52000.0)
