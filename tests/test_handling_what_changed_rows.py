"""A change that happened must produce a row, and the row must not print a zero.

The Setup Comparison panel lists what changed between two setups. It used to gate each row on
a drop threshold (50 Nm/rad on the anti-roll bars, 5 mm on CG height, 1 kg on mass) and print
the delta with whole-number formatting, so a real 40 Nm/rad bar step produced no row at all
and the panel said nothing changed. A reader sees a checked result that says "no change" for a
change the solver applied, which is worse than a wrong number.
"""
import copy

from suspensionlab.physics.handling_analysis import compare_handling_setups
from suspensionlab.physics.handling_model import HandlingParams


def _rows(result):
    return {row["parameter"]: row for row in result["what_changed"]}


def test_a_forty_nm_per_rad_bar_step_produces_a_row():
    a = HandlingParams()
    b = copy.deepcopy(a)
    b.K_arb_f = a.K_arb_f + 40.0

    rows = _rows(compare_handling_setups(a, b, speed_kph=100.0))

    assert "Front Anti-Roll Bar Stiffness" in rows, (
        "a 40 Nm/rad front bar change is a real change and must appear in what_changed"
    )
    assert rows["Front Anti-Roll Bar Stiffness"]["delta"] == "+40.00 Nm/rad"


def test_a_small_cg_height_step_produces_a_row():
    a = HandlingParams()
    b = copy.deepcopy(a)
    b.h_cg_s = a.h_cg_s + 0.002

    rows = _rows(compare_handling_setups(a, b, speed_kph=100.0))

    assert "Center of Gravity Height" in rows
    assert rows["Center of Gravity Height"]["delta"] == "+2.00 mm"


def test_no_row_prints_a_zero_delta():
    a = HandlingParams()
    b = copy.deepcopy(a)
    b.K_arb_f = a.K_arb_f + 40.0
    b.K_arb_r = a.K_arb_r - 40.0
    b.m = a.m + 2.0

    for row in compare_handling_setups(a, b, speed_kph=100.0)["what_changed"]:
        assert not row["delta"].lstrip("+").startswith("0.00"), row


def test_identical_setups_report_nothing_changed():
    a = HandlingParams()

    assert compare_handling_setups(a, copy.deepcopy(a), speed_kph=100.0)["what_changed"] == []
