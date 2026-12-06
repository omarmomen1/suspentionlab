"""Track width is a solver input the handling page never let anyone set.

The page seeds track from the workspace vehicle (class-typical 1.62 m) and had no control for
it, while mass and CG height are editable beside it. The solver uses track for lateral load
transfer, so a page that cannot be told the track is sending the solver an assumption it never
shows as editable. These tests pin the solver's side of that: the same car at two tracks does
not produce the same load transfer.
"""

import pytest

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams

TRACKS = (1.62, 1.60)


def _params(track: float) -> HandlingParams:
    p = HandlingParams()
    p.tw_f = track
    p.tw_r = track
    p.m = 1200.0
    p.h_cg_s = 0.40
    p.K_spring_f = 30000.0
    p.K_spring_r = 30000.0
    p.K_arb_f = 20000.0
    p.K_arb_r = 10000.0
    return p


def _loaded_point(p: HandlingParams) -> dict:
    pts = compute_handling_diagram(p, speed_kph=100.0)["points"]
    loaded = [pt for pt in pts if pt["ay_g"] > 0.4]
    assert loaded, "the sweep must produce points above 0.4 G"
    return loaded[len(loaded) // 2]


def test_the_solver_returns_different_load_transfer_for_two_track_widths():
    wide = _loaded_point(_params(TRACKS[0]))
    narrow = _loaded_point(_params(TRACKS[1]))
    assert wide["ay_g"] == pytest.approx(narrow["ay_g"], abs=1e-9), "compare the same operating point"
    # A narrower track transfers more load for the same lateral force: the front inner wheel
    # is more heavily unloaded and the outer wheel carries more.
    assert wide["Fz_fl"] != pytest.approx(narrow["Fz_fl"], abs=1e-6), (
        f"Fz_fl is identical at 1.62 m ({wide['Fz_fl']}) and 1.60 m ({narrow['Fz_fl']}), "
        "so track is not reaching the load transfer"
    )
    assert narrow["Fz_fr"] > wide["Fz_fr"], "the narrower track must load the outer wheel more"
    assert narrow["delta_fz_geom_f"] != pytest.approx(wide["delta_fz_geom_f"], abs=1e-6)


def test_the_difference_is_large_enough_to_change_what_the_page_reports():
    wide = _loaded_point(_params(TRACKS[0]))
    narrow = _loaded_point(_params(TRACKS[1]))
    delta = abs(narrow["Fz_fr"] - wide["Fz_fr"])
    assert delta > 1.0, f"the two tracks differ by only {delta:.3f} N at the outer front wheel"
