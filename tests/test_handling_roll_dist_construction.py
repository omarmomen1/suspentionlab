"""A roll_dist supplied at construction must be honoured, exactly like one assigned afterwards.

Regression: ``HandlingParams.__post_init__`` recomputed ``roll_dist`` from spring + ARB roll
stiffness whenever those stiffnesses differed from the dataclass defaults, so a value passed to the
constructor was silently discarded on every preset, API payload and trial setup that carries real
stiffnesses.  roll_dist 0.55, 0.64 and 0.70 all produced the same front roll stiffness and the same
front load transfer fraction, with no warning.

Leaving ``roll_dist`` unset must still couple the front fraction to spring + ARB stiffness, which is
the long-standing behaviour every default-constructed caller relies on.
"""
from __future__ import annotations

import dataclasses

import pytest

from suspensionlab.physics.handling_analysis import compute_handling_diagram
from suspensionlab.physics.handling_model import HandlingParams, effective_roll_dist
from suspensionlab.physics.vehicle_presets import CANONICAL_PRESETS

ROLL_DIST_INPUTS = (0.55, 0.64, 0.70)


def _preset_params() -> HandlingParams:
    """A real preset: non-default spring and ARB stiffnesses, the case that used to lose the value."""
    p = CANONICAL_PRESETS["compact_hatchback"].to_handling_params()
    assert (p.K_spring_f, p.K_spring_r, p.K_arb_f, p.K_arb_r, p.tw_f, p.tw_r) != (
        30000.0, 30000.0, 20000.0, 10000.0, 1.6, 1.6,
    ), "preset no longer carries non-default stiffness, the regression cannot be exercised"
    return p


def _front_lt_fraction(p: HandlingParams) -> float:
    """Front share of the roll-stiffness-driven lateral load transfer, taken from the handling diagram."""
    diag = compute_handling_diagram(p, speed_kph=100.0, max_ay_g=0.6, n_points=8)
    point = next(q for q in diag["points"] if q["ay_g"] > 0.3)
    elast_f = point["delta_fz_elast_f"]
    elast_r = point["delta_fz_elast_r"]
    return elast_f / (elast_f + elast_r)


def test_construction_roll_dist_is_honoured_and_tracks_the_input():
    base = _preset_params()
    stiffness, fractions = [], []
    for rd in ROLL_DIST_INPUTS:
        p = dataclasses.replace(base, roll_dist=rd)
        stiffness.append(effective_roll_dist(p))
        fractions.append(_front_lt_fraction(p))

    for rd, k in zip(ROLL_DIST_INPUTS, stiffness):
        assert k == pytest.approx(rd, abs=1e-9), (
            f"roll_dist {rd} supplied at construction came back as {k}"
        )

    assert len({round(k, 6) for k in stiffness}) == len(ROLL_DIST_INPUTS), stiffness
    assert stiffness[0] < stiffness[1] < stiffness[2], stiffness
    assert fractions[0] < fractions[1] < fractions[2], fractions
    for rd, f in zip(ROLL_DIST_INPUTS, fractions):
        assert f == pytest.approx(rd, abs=0.01), (rd, f)


def test_construction_and_post_construction_paths_agree():
    base = _preset_params()
    built_with_it = dataclasses.replace(base, roll_dist=0.64)
    set_afterwards = dataclasses.replace(base)
    set_afterwards.roll_dist = 0.64
    assert effective_roll_dist(built_with_it) == pytest.approx(
        effective_roll_dist(set_afterwards), abs=1e-12
    )


def test_unset_roll_dist_still_derives_from_stiffness():
    p = _preset_params()
    k_roll_f = 0.5 * p.K_spring_f * (p.tw_f ** 2) + p.K_arb_f
    k_roll_r = 0.5 * p.K_spring_r * (p.tw_r ** 2) + p.K_arb_r
    assert effective_roll_dist(p) == pytest.approx(k_roll_f / (k_roll_f + k_roll_r), abs=1e-12)


def test_stiffness_change_after_construction_still_recomputes():
    p = dataclasses.replace(_preset_params(), roll_dist=0.64)
    p.K_arb_f = 60000.0
    k_roll_f = 0.5 * p.K_spring_f * (p.tw_f ** 2) + p.K_arb_f
    k_roll_r = 0.5 * p.K_spring_r * (p.tw_r ** 2) + p.K_arb_r
    assert effective_roll_dist(p) == pytest.approx(k_roll_f / (k_roll_f + k_roll_r), abs=1e-12)
