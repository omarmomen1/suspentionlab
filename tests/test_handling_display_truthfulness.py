"""What the handling page shows must be what the solver computed, at a precision that does not lie.

Three defects, one class: a number or a label on screen that the solver never produced.

1. The 4-corner tire panel multiplied the axle utilization by hardcoded factors - 0.75 front
   left, 1.15 front right, 0.78 rear left, 1.08 rear right - and printed each product as that
   wheel's utilization. Three of the four numbers on screen were the solver's number times a
   constant nothing justified, and the constant pushed the inner wheel down and the outer wheel
   up, which is the opposite of what a load-sensitive tire does at a shared slip angle.
2. A real Kus change of 0.003 deg/g printed with two decimals as "+0.00 deg/g", which reads as
   "nothing changed".
3. The steering plots were titled "Steering Wheel Angle" while plotting the road-wheel angle.
   The axis title is covered by the frontend test, since the label is built in the frontend.
"""

import math

import pytest

from suspensionlab.physics.handling_analysis import (
    compare_handling_setups,
    compute_handling_diagram,
    format_measured_delta,
)
from suspensionlab.physics.handling_model import HandlingParams
from suspensionlab.physics.magic_formula import calc_tire_forces


def _diagram() -> dict:
    return compute_handling_diagram(HandlingParams(), speed_kph=100.0, max_ay_g=1.30)


def _loaded_point() -> dict:
    """A steady-state point with real lateral acceleration, where load transfer is present."""
    pts = _diagram()["points"]
    loaded = [pt for pt in pts if pt["ay_g"] > 0.3]
    assert loaded, "the diagram must produce points above 0.3 G"
    return loaded[len(loaded) // 2]


# ── 1. Per-wheel utilization is the tire model's number ──────────────────────

def test_every_loaded_point_reports_four_per_wheel_utilizations():
    """The panel needs a number per wheel; before this, the field did not exist at all."""
    pt = _loaded_point()
    for key in ("mu_util_fl", "mu_util_fr", "mu_util_rl", "mu_util_rr"):
        assert key in pt, f"{key} missing from the diagram point"
        assert pt[key] is not None, f"{key} is null at {pt['ay_g']:.2f} G"
        assert math.isfinite(pt[key])


def test_per_wheel_utilization_is_the_tire_force_over_that_wheels_own_load():
    """Each value must equal |Fy| / Fz for that wheel, not the axle figure times a constant.

    The tire model is load sensitive, so a constant multiple of the axle utilization cannot
    reproduce these four numbers: the check recomputes each one from that wheel's own load and
    the axle's solved slip angle.
    """
    p = HandlingParams()
    pt = _loaded_point()
    alpha_f = math.radians(pt["alpha_f_deg"])
    alpha_r = math.radians(pt["alpha_r_deg"])
    for key, fz_key, alpha in (
        ("mu_util_fl", "Fz_fl", alpha_f),
        ("mu_util_fr", "Fz_fr", alpha_f),
        ("mu_util_rl", "Fz_rl", alpha_r),
        ("mu_util_rr", "Fz_rr", alpha_r),
    ):
        _, fy = calc_tire_forces(pt[fz_key], alpha, 0.0, 0.0, p.tire_coeffs)
        expected = abs(fy) / pt[fz_key]
        assert pt[key] == pytest.approx(expected, abs=1e-3), (
            f"{key} at {pt['ay_g']:.2f} G is {pt[key]}, but |Fy|/Fz for that wheel is {expected:.6f}"
        )


def test_the_loaded_outer_wheel_reports_lower_utilization_than_the_inner():
    """Both wheels of an axle share a slip angle, so the lighter inner wheel works harder.

    This is the direction the hardcoded factors got backwards: they pushed the outer wheel up
    by 1.15 and the inner down by 0.75.
    """
    pt = _loaded_point()
    assert pt["Fz_fr"] > pt["Fz_fl"], "a left turn must load the right-hand wheels"
    assert pt["mu_util_fl"] > pt["mu_util_fr"], (
        f"front inner {pt['mu_util_fl']} should exceed outer {pt['mu_util_fr']} at {pt['ay_g']:.2f} G"
    )
    assert pt["mu_util_rl"] > pt["mu_util_rr"], (
        f"rear inner {pt['mu_util_rl']} should exceed outer {pt['mu_util_rr']} at {pt['ay_g']:.2f} G"
    )


def test_the_straight_line_point_reports_zero_utilization_for_every_wheel():
    """No lateral force means zero utilization, which is a real number, not a blank."""
    zero = _diagram()["points"][0]
    assert zero["ay_g"] == 0.0
    for key in ("mu_util_fl", "mu_util_fr", "mu_util_rl", "mu_util_rr"):
        assert zero[key] == 0.0


# ── 2. A real change never prints as zero ────────────────────────────────────

def test_a_small_real_delta_does_not_print_as_zero():
    assert format_measured_delta(0.003, "deg/g") == "+0.003 deg/g"
    assert format_measured_delta(-0.003, "deg/g") == "-0.003 deg/g"


def test_a_true_zero_still_prints_as_zero():
    assert format_measured_delta(0.0, "deg/g") == "0.00 deg/g"


def test_ordinary_deltas_keep_two_decimals():
    assert format_measured_delta(0.0123, "deg/g") == "+0.01 deg/g"
    assert format_measured_delta(-0.42, "G") == "-0.42 G"


def test_a_delta_too_small_for_three_decimals_says_so_instead_of_zero():
    assert format_measured_delta(0.0002, "deg/g") == "+<0.001 deg/g"
    assert format_measured_delta(-0.0002, "deg/g") == "-<0.001 deg/g"


def test_no_non_zero_delta_ever_formats_as_a_bare_zero():
    """The defect the other agent saw: a real ARB change rendering as "+0.00 deg/g"."""
    for value in (0.003, -0.003, 0.0009, -0.0009, 0.0001, 1e-9):
        text = format_measured_delta(value, "deg/g")
        assert text != "0.00 deg/g", f"{value} formatted as a zero"
        assert "+0.00 " not in text and "-0.00 " not in text, f"{value} formatted as {text}"


# ── 2b. The comparison text the page shows is the same surface ───────────────

def test_a_real_kus_change_is_not_reported_as_zero_in_the_comparison_text():
    """The page prints comparison.why verbatim. A +0.004 deg/g change said "+0.00 deg/g".

    20 kg of mass moves Kus by four thousandths of a deg/g, and the comparison text told the
    reader the change was zero while also asserting that Kus shifted.
    """
    setup_a = HandlingParams()
    setup_b = HandlingParams()
    setup_b.m = setup_a.m + 20.0
    result = compare_handling_setups(setup_a, setup_b)
    delta = result["metrics_summary"]["delta_kus"]
    assert delta != 0.0, "this pair must produce a non-zero Kus change"
    why = result["why"]
    assert "delta Kus is +0.00 deg/g" not in why
    assert f"{delta:+.3f} deg/g" in why, why
