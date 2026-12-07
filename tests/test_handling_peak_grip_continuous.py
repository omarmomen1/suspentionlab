"""Peak lateral grip on /handling is located, not read off a sweep grid.

The bounded handling diagram sweeps 0..1.30 G in 40 points (0.0333 G apart) and used to
report the first saturated grid point as ay_peak_g. Any setup change smaller than one grid
step then left peak grip identical to the digit. These tests pin the behaviour a user turning
the front anti-roll bar relies on: the reported peak is the real saturation point, so it moves
with the bar.
"""

import numpy as np

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_diagram_bounded import compute_handling_diagram_bounded
from suspensionlab.physics.handling_model import HandlingParams

SATURATED = ("FRONT_SATURATED", "REAR_SATURATED")
TW = 1.6
K_SPRING = 30000.0
K_ARB_R = 10000.0


def _car(k_arb_f: float) -> HandlingParams:
    """The /handling page's default car, with only the front bar changed."""
    front = 0.5 * K_SPRING * TW * TW + k_arb_f
    rear = 0.5 * K_SPRING * TW * TW + K_ARB_R
    return HandlingParams(
        m=1200.0, h_cg=0.40, h_cg_s=0.40,
        K_spring_f=K_SPRING, K_spring_r=K_SPRING,
        K_arb_f=k_arb_f, K_arb_r=K_ARB_R,
        tw_f=TW, tw_r=TW, C_l=1.65, C_d=0.30, frontal_area=2.2,
        roll_dist=front / (front + rear),
    )


def _grid_g(n_points: int = 40, max_ay_g: float = 1.30) -> np.ndarray:
    return np.linspace(0.0, max_ay_g, n_points)


def _saturated_at(p: HandlingParams, ay_g: float) -> bool:
    """Independent saturation test: the frozen per-point physics at exactly ay_g."""
    probe = compute_handling_diagram(p=p, speed_kph=100.0, max_ay_g=ay_g, n_points=2)
    return probe["points"][-1]["state"] in SATURATED


def test_peak_grip_is_not_a_sweep_grid_value():
    for k_arb_f in (20000.0, 35000.0):
        peak = compute_handling_diagram_bounded(_car(k_arb_f), speed_kph=100.0)["ay_peak_g"]
        on_grid = np.isclose(_grid_g(), peak, atol=5e-4).any()
        assert not on_grid, f"ay_peak_g {peak} for front ARB {k_arb_f} is a sweep grid value"


def test_peak_grip_is_the_saturation_point():
    p = _car(20000.0)
    peak = compute_handling_diagram_bounded(p, speed_kph=100.0)["ay_peak_g"]
    assert not _saturated_at(p, peak - 2e-3), "an axle is already saturated below the reported peak"
    assert _saturated_at(p, peak + 2e-3), "no axle is saturated just above the reported peak"


def test_invariant_peak_grip_sits_between_the_last_free_point_and_the_first_saturated_point():
    # An invariant, not a proof of the fix: it also holds on master. It stops a later change from
    # putting the peak outside the bracket the sweep found.
    d = compute_handling_diagram_bounded(_car(20000.0), speed_kph=100.0)
    pts = d["points"]
    assert pts[-1]["state"] in SATURATED
    assert pts[-2]["ay_g"] < d["ay_peak_g"] <= pts[-1]["ay_g"]


def test_peak_grip_moves_with_the_front_bar():
    soft = compute_handling_diagram_bounded(_car(20000.0), speed_kph=100.0)["ay_peak_g"]
    stiff = compute_handling_diagram_bounded(_car(35000.0), speed_kph=100.0)["ay_peak_g"]
    assert soft != stiff
    # More front roll stiffness shifts load transfer onto a front axle that is already the limit.
    assert stiff < soft
