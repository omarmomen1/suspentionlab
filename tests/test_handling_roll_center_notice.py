"""The assumption notice must name the roll centre heights the solve actually used.

The page printed "0.10 m front / 0.12 m rear" while the frozen sweep ran on its own
default kinematics table at 0.05 m / 0.06 m, so the one panel that discloses an
assumption was disclosing a number nobody used. These tests pin the notice to the
resolved heights rather than to a constant.
"""
import sys

import pytest

sys.path.insert(0, "src")

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_diagram_bounded import (
    _FALLBACK_ROLL_CENTER_M,
    compute_handling_diagram_bounded,
    resolve_roll_center_heights,
    roll_center_notice,
)
from suspensionlab.physics.handling_model import HandlingParams


class _FixedLUT:
    """A kinematics table whose static roll centre height is a known value."""

    def __init__(self, h_rc: float) -> None:
        self._h_rc = h_rc

    def evaluate(self, travel_m: float) -> dict:
        return {"h_rc": self._h_rc}


def _car() -> HandlingParams:
    return HandlingParams(
        m=1320.0,
        h_cg=0.42,
        tw_f=1.62,
        tw_r=1.62,
        K_wheel_f=30000.0,
        K_wheel_r=30000.0,
        K_arb_f=20000.0,
        K_arb_r=10000.0,
        C_l=1.65,
        C_d=0.30,
        frontal_area=2.2,
    )


def test_notice_names_the_heights_the_default_car_actually_uses():
    """With no K&C data the solve runs on the model's own table, and the notice says so."""
    car = _car()
    diagram = compute_handling_diagram_bounded(car, speed_kph=100.0, max_ay_g=1.30)
    used = diagram["roll_center_heights_m"]

    # The model's default table sits at 0.05 / 0.06, not at the 0.10 / 0.12 fallback.
    assert used == {"front": 0.05, "rear": 0.06}
    assert "0.05 m front / 0.06 m rear" in roll_center_notice(diagram)


@pytest.mark.parametrize("front,rear", [(0.08, 0.14), (0.12, 0.09), (0.03, 0.20)])
def test_notice_matches_a_supplied_kinematics_table(front, rear):
    car = _car()
    car.kinematics_lut_f = _FixedLUT(front)
    car.kinematics_lut_r = _FixedLUT(rear)
    diagram = compute_handling_diagram_bounded(car, speed_kph=100.0, max_ay_g=1.30)

    assert resolve_roll_center_heights(car) == {"front": front, "rear": rear}
    notice = roll_center_notice(diagram)
    assert f"{front:.2f} m front" in notice
    assert f"{rear:.2f} m rear" in notice


def test_the_notice_tracks_the_numbers_not_just_the_string():
    """Changing the heights changes both the notice and the understeer the page prints.

    This is the assertion that fails if the notice goes back to naming a constant: the
    two cars below produce different Kus at 1 G, so a single fixed string cannot
    describe both.
    """
    low, high = _car(), _car()
    low.kinematics_lut_f, low.kinematics_lut_r = _FixedLUT(0.05), _FixedLUT(0.06)
    high.kinematics_lut_f, high.kinematics_lut_r = _FixedLUT(0.15), _FixedLUT(0.06)

    d_low = compute_handling_diagram_bounded(low, speed_kph=100.0, max_ay_g=1.30)
    d_high = compute_handling_diagram_bounded(high, speed_kph=100.0, max_ay_g=1.30)

    def kus_at_one(diagram):
        return min(diagram["points"], key=lambda q: abs(q["ay_g"] - 1.0))["kus_deg_per_g"]

    assert kus_at_one(d_high) > kus_at_one(d_low)
    assert roll_center_notice(d_low) != roll_center_notice(d_high)
    assert "0.15 m front" in roll_center_notice(d_high)


def test_the_bounded_wrapper_reports_the_heights_the_frozen_sweep_used():
    """The bounded diagram truncates the frozen sweep; it must not change the car."""
    car = _car()
    car.kinematics_lut_f = _FixedLUT(0.08)
    car.kinematics_lut_r = _FixedLUT(0.14)

    frozen = compute_handling_diagram(car, speed_kph=100.0, max_ay_g=1.30)
    bounded = compute_handling_diagram_bounded(car, speed_kph=100.0, max_ay_g=1.30)

    # Same sweep, same first point, so the heights reported describe the same solve.
    assert bounded["points"][0] == frozen["points"][0]
    assert bounded["roll_center_heights_m"] == {"front": 0.08, "rear": 0.14}


def test_the_fallback_pair_is_the_pair_the_default_table_actually_sits_at():
    """The constant and the model's canonical table cannot drift apart again.

    They disagreed once: the notice printed 0.10 / 0.12 while the sweep evaluated a table sitting
    at 0.05 / 0.06, so the one panel disclosing the assumption disclosed a number nobody used.
    """
    default = HandlingParams()
    assert _FALLBACK_ROLL_CENTER_M["front"] == pytest.approx(default.kinematics_lut_f.evaluate(0.0)["h_rc"])
    assert _FALLBACK_ROLL_CENTER_M["rear"] == pytest.approx(default.kinematics_lut_r.evaluate(0.0)["h_rc"])
