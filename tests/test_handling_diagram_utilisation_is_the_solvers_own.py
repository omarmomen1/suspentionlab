"""Each diagram point's axle utilisation has to be the number its own forces and loads imply.

The page once scaled the axle figure by 0.75, 1.15, 0.78 and 1.08 to make four wheels look
plausible. A scale factor applied to one axle is exactly what this test makes impossible to repeat:
the utilisation is re-derived here from the point's own lateral acceleration and the two wheel loads
printed beside it, and compared to the value the payload reports.

The tolerance is far tighter than the smallest factor that incident used, so a repeat of it fails
rather than passing as rounding.
"""
import pytest

# The payload's own printed resolutions: ay to three decimals, each wheel load to two, mu_util to
# four. Half a unit in the last printed place, named here so the tolerance below is a derivation
# rather than a number chosen to pass.
HALF_UNIT_AT_AY = 0.5 * 10 ** -3
HALF_UNIT_AT_LOAD = 0.5 * 10 ** -2
HALF_UNIT_AT_MU = 0.5 * 10 ** -4

from suspensionlab.physics.handling_analysis import HandlingParams, compute_handling_diagram


@pytest.mark.parametrize("axle,load_keys,arm", [
    ("f", ("Fz_fl", "Fz_fr"), "b"),
    ("r", ("Fz_rl", "Fz_rr"), "a"),
])
def test_the_reported_utilisation_is_the_demand_over_the_load_it_printed(axle, load_keys, arm):
    p = HandlingParams()
    diagram = compute_handling_diagram(p, speed_kph=100.0, n_points=40)
    wheelbase = p.a + p.b
    checked = 0
    for point in diagram["points"]:
        ay = float(point["ay_ms2"])
        if ay <= 0.0:
            continue
        demand = p.m * (getattr(p, arm) / wheelbase) * ay
        load = float(point[load_keys[0]]) + float(point[load_keys[1]])
        if load <= 0.0:
            continue
        expected = demand / load
        reported = float(point[f"mu_util_{axle}"])
        # The tolerance is the rounding the payload itself applies, propagated through the ratio:
        # ay is printed to three decimals, each wheel load to two, and mu_util to four. Those are
        # the only ways this ratio can move without a factor being applied, so anything larger than
        # their sum is a scale factor and not arithmetic. No lower bound is needed: every term is a
        # relative error, so the bound stays meaningful as ay goes to zero.
        relative = (HALF_UNIT_AT_AY / ay) + (2.0 * HALF_UNIT_AT_LOAD / load)
        absolute = HALF_UNIT_AT_MU
        assert abs(reported - expected) <= expected * relative + absolute, (
            f"point at {point['ay_g']:.2f} g: reported mu_util_{axle} = {reported:.4f}, but the "
            f"demand {demand:.1f} N over the {load:.1f} N printed beside it is {expected:.4f} - a "
            f"factor of {reported / expected:.3f} has been applied to this axle, and the printed "
            f"rounding can only account for {expected * relative + absolute:.6f}"
        )
        checked += 1
    assert checked > 0, "no point carried a positive lateral acceleration to check"
