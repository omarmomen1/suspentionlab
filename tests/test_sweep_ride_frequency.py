"""The sweep reports the winning cell's ride frequency, and it is the model's number.

The page shows the best spring and the best damping. It also shows the sprung ride frequency of
that winning cell, because that is the figure that says what kind of car the answer describes.

The number has to come from the model, not from the page: min_f_n_hz is asserted here to equal
compute_modal_properties()["f_n_s"] for the winning cell's QuarterCarParams, which is the same
call a quarter-car analysis makes for the same spring and damper. A page that recomputed it
from k_s and the motion ratio would report the undamped sqrt(k_w/m_s) instead, about 2 percent
high at the default corner (0.957 Hz against the model's 0.935 Hz), and these tests would fail
on it.
"""
import pytest

from suspensionlab.backend.api.routes.simulate.sweep import perform_sweep_sync
from suspensionlab.physics.quarter_car import QuarterCarParams, compute_modal_properties

BALANCED = {
    "grid_res": 8,
    "var_x": "Spring Rate (ks)",
    "var_y": "Damping (c)",
    "objective": "Balanced (Comfort + Grip)",
}


def _winner_params(payload: dict, out: dict) -> QuarterCarParams:
    """The QuarterCarParams the sweep solved at the winning cell, rebuilt from its own answer."""
    p = QuarterCarParams()
    for axis, value in (("var_x", out["min_x"]), ("var_y", out["min_y"])):
        name = payload[axis]
        if "Spring" in name:
            p.k_s = value
        elif "Damping" in name:
            p.c = value
        else:
            p.k_t = value
    return p


def test_ride_frequency_is_the_models_sprung_frequency_at_the_winning_cell():
    out = perform_sweep_sync(BALANCED)
    modal = compute_modal_properties(_winner_params(BALANCED, out))
    assert out["min_f_n_hz"] == pytest.approx(modal["f_n_s"], rel=1e-12)
    # the sprung mode, not wheel hop. The same params report both, and the page's number is
    # the sprung one: if it reported wheel hop it would equal f_n_u, which is a different
    # number for these params. Comparing the two model frequencies, rather than pinning a
    # 5 Hz band, is the claim the old bounds were proxying for.
    assert modal["f_n_u"] != pytest.approx(modal["f_n_s"], rel=1e-3)
    assert out["min_f_n_hz"] != pytest.approx(modal["f_n_u"], rel=1e-3)


def test_ride_frequency_moves_with_the_winning_cell():
    """A different grid, a different winner, a different frequency, each the model's own."""
    stiff = {
        "grid_res": 6,
        "var_x": "Spring Rate (ks)",
        "var_y": "Tire Stiffness (kt)",
        "objective": "Balanced",
    }
    out = perform_sweep_sync(stiff)
    modal = compute_modal_properties(_winner_params(stiff, out))
    assert out["min_f_n_hz"] == pytest.approx(modal["f_n_s"], rel=1e-12)
    # a spring-only and tire-only grid pins the softest spring, so this is the low end of the
    # box rather than the Balanced corner, and the two answers must not be the same number
    balanced = perform_sweep_sync(BALANCED)
    assert out["min_f_n_hz"] != balanced["min_f_n_hz"]


def test_the_response_keeps_its_grid_and_winner_keys():
    out = perform_sweep_sync(BALANCED)
    assert set(out) == {"X", "Y", "Z", "min_x", "min_y", "min_z", "min_f_n_hz"}
    assert len(out["X"]) == BALANCED["grid_res"]
    assert len(out["Z"]) == BALANCED["grid_res"]
