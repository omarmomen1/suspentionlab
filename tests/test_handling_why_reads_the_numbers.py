"""The Why paragraph and the summary lists must not disagree about the same run.

The roll-stiffness explanation used to end "Kus ... upward by {delta}. The front axle now
saturates before the rear, inducing understeer." with no condition on the delta, while the list
directly above it could say "Steady-state balance remained virtually identical" about the same
comparison. Both now read one constant, KUS_BALANCE_CLAIM_DEG_PER_G, so they cannot contradict
each other whatever the delta is, and neither may print a zero for a value that is not zero.
"""
import copy
import re

from suspensionlab.physics.handling_analysis import (
    KUS_BALANCE_CLAIM_DEG_PER_G,
    _balance_verdict,
    compare_handling_setups,
    format_measured_delta,
)
from suspensionlab.physics.handling_model import HandlingParams

CLAIM = "runs closer to saturation"
NOT_SHOWN = "does not claim the balance moved"
IDENTICAL = "virtually identical"


def _delta_kus(result):
    return result["diagram_b"]["kus_linear_deg_per_g"] - result["diagram_a"]["kus_linear_deg_per_g"]


def test_a_bar_step_below_the_claim_constant_is_not_explained_as_a_balance_shift():
    a = HandlingParams()
    b = copy.deepcopy(a)
    b.K_arb_f = a.K_arb_f + 20000.0

    result = compare_handling_setups(a, b, speed_kph=100.0)

    assert abs(round(_delta_kus(result), 3)) < KUS_BALANCE_CLAIM_DEG_PER_G
    assert NOT_SHOWN in result["why"]
    assert CLAIM not in result["why"]
    # The list above it must agree: it may only say the balance is unchanged when the paragraph
    # is also not claiming a change.
    assert any(IDENTICAL in line for line in result["what_improved"])


def test_the_claim_is_made_only_at_or_above_the_shared_constant():
    assert CLAIM in _balance_verdict(KUS_BALANCE_CLAIM_DEG_PER_G, understeer_claimed=True)
    assert CLAIM in _balance_verdict(-KUS_BALANCE_CLAIM_DEG_PER_G, understeer_claimed=False)
    assert CLAIM not in _balance_verdict(KUS_BALANCE_CLAIM_DEG_PER_G - 0.001, understeer_claimed=True)
    assert CLAIM not in _balance_verdict(-(KUS_BALANCE_CLAIM_DEG_PER_G - 0.001), understeer_claimed=False)


def test_a_paragraph_claim_always_comes_with_a_list_that_is_not_silent():
    a = HandlingParams()
    for mutate in (
        lambda b: setattr(b, "K_arb_f", b.K_arb_f + 20000.0),
        lambda b: setattr(b, "roll_dist", 0.80),
        lambda b: setattr(b, "m", 1600.0),
        lambda b: setattr(b, "h_cg_s", 0.60),
    ):
        b = copy.deepcopy(a)
        mutate(b)
        result = compare_handling_setups(a, b, speed_kph=100.0)
        if CLAIM in result["why"]:
            assert not any(IDENTICAL in line for line in result["what_improved"]), result["why"]
            assert abs(round(_delta_kus(result), 3)) >= KUS_BALANCE_CLAIM_DEG_PER_G


def test_the_paragraph_prints_the_delta_it_measured():
    a = HandlingParams()
    for delta_roll in (0.56, 0.60, 0.65):
        b = copy.deepcopy(a)
        b.roll_dist = delta_roll
        result = compare_handling_setups(a, b, speed_kph=100.0)
        measured = format_measured_delta(_delta_kus(result), "deg/g")
        assert measured in result["why"], (delta_roll, measured, result["why"][-300:])


def test_the_paragraph_never_prints_a_zero_for_a_non_zero_delta():
    a = HandlingParams()
    for delta_roll in (0.551, 0.555, 0.56):
        b = copy.deepcopy(a)
        b.roll_dist = delta_roll
        result = compare_handling_setups(a, b, speed_kph=100.0)
        delta = _delta_kus(result)
        if delta != 0.0:
            assert not re.search(r"(?<![<>])[+-]?0\.00 deg/g", result["why"]), result["why"][-300:]


def test_the_paragraph_never_states_a_direction_the_model_did_not_produce():
    a = HandlingParams()
    b = copy.deepcopy(a)
    b.roll_dist = 0.35  # the other way: Kus falls, so no understeer claim is allowed

    result = compare_handling_setups(a, b, speed_kph=100.0)

    assert _delta_kus(result) < 0
    assert "inducing understeer" not in result["why"]


def test_the_fallback_says_no_change_rather_than_printing_a_zero():
    """A small bar step lands in the mass/CG fallback. When nothing moved, say so in words."""
    a = HandlingParams()
    b = copy.deepcopy(a)
    b.K_arb_f = a.K_arb_f + 40.0

    result = compare_handling_setups(a, b, speed_kph=100.0)

    assert _delta_kus(result) == 0.0
    assert "did not change at the 0.001 deg/g" in result["why"]
    assert "0.00 deg/g" not in result["why"]


def test_the_claim_reads_the_constant_and_not_a_literal(monkeypatch):
    """Mutating the constant must move the rendered claim, and restoring it must put it back.

    The paragraph used to carry its own threshold as a literal, which is how it came to contradict
    the list above it. This fails if anyone puts a literal back: the rendered text has to follow
    KUS_BALANCE_CLAIM_DEG_PER_G at call time, both the number it prints and the verdict it reaches.
    """
    import suspensionlab.physics.handling_analysis as ha

    real = ha.KUS_BALANCE_CLAIM_DEG_PER_G

    a = HandlingParams()
    b = copy.deepcopy(a)
    b.K_arb_f = a.K_arb_f + 20000.0

    baseline = compare_handling_setups(a, b, speed_kph=100.0)
    delta = abs(round(_delta_kus(baseline), 3))
    assert 0.0 < delta < real, delta
    assert NOT_SHOWN in baseline["why"]
    assert f"{real:.2f} deg/g" in baseline["why"]

    # A wider constant must be the number the paragraph prints.
    monkeypatch.setattr(ha, "KUS_BALANCE_CLAIM_DEG_PER_G", 0.40)
    wider = compare_handling_setups(a, b, speed_kph=100.0)
    assert "0.40 deg/g" in wider["why"]
    assert f"{real:.2f} deg/g" not in wider["why"]
    assert NOT_SHOWN in wider["why"]

    # A constant below the measured delta must flip the verdict the paragraph reaches.
    monkeypatch.setattr(ha, "KUS_BALANCE_CLAIM_DEG_PER_G", delta / 2)
    flipped = compare_handling_setups(a, b, speed_kph=100.0)
    assert flipped["why"] != baseline["why"]
    assert CLAIM in flipped["why"]
    assert NOT_SHOWN not in flipped["why"]

    monkeypatch.undo()
    restored = compare_handling_setups(a, b, speed_kph=100.0)
    assert restored["why"] == baseline["why"]
    assert ha.KUS_BALANCE_CLAIM_DEG_PER_G == real
