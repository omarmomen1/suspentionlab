"""The handling model splits a total mass into sprung and unsprung without scaling the axles.

A caller that sent `m` and left `m_s` at its default had `m_s`, `m_uf` and `m_ur` all multiplied by
`m / 1200`, so the unsprung mass became a function of the car's total mass. The default 1200 kg car
silently carried 200 kg of it, 16.7% of the car, and the same car at 275 kg carried 45.83 kg where the
FS EV trial path uses 37.5 + 37.5 = 75 kg.

These tests are model-level: they call `HandlingParams` directly, which is the frozen file this branch
re-certifies.
"""
from __future__ import annotations

import pytest

from suspensionlab.physics.handling_model import HandlingParams

CAR = {
    "h_cg": 0.42,
    "tw_f": 1.62,
    "tw_r": 1.62,
    "K_wheel_f": 30000.0,
    "K_wheel_r": 30000.0,
    "K_arb_f": 20000.0,
    "K_arb_r": 10000.0,
}


def test_a_total_mass_keeps_the_axle_figures_and_gives_the_sprung_mass_the_rest():
    p = HandlingParams(m=1320.0, **CAR)

    assert (p.m_uf, p.m_ur) == (100.0, 100.0)
    assert p.m_s == pytest.approx(1120.0)
    assert p.m_s + p.m_uf + p.m_ur == pytest.approx(1320.0)


def test_the_fs_ev_trial_figures_are_what_the_split_produces():
    """m 275, m_s 200, m_uf 37.5, m_ur 37.5 per axle is the one set with a source behind it."""
    p = HandlingParams(m=275.0, m_uf=37.5, m_ur=37.5, **CAR)

    assert p.m_s == pytest.approx(200.0)
    assert (p.m_uf, p.m_ur) == (37.5, 37.5)


def test_unsprung_mass_does_not_move_when_the_cars_total_mass_moves():
    light = HandlingParams(m=900.0, m_uf=75.0, m_ur=75.0, **CAR)
    heavy = HandlingParams(m=1600.0, m_uf=75.0, m_ur=75.0, **CAR)

    assert (light.m_uf, light.m_ur) == (75.0, 75.0)
    assert (heavy.m_uf, heavy.m_ur) == (75.0, 75.0)
    assert light.m_s == pytest.approx(750.0)
    assert heavy.m_s == pytest.approx(1450.0)


def test_a_sprung_mass_that_lands_on_the_default_is_not_rebuilt():
    """1075 - 75 lands exactly on the 1000 kg default, which used to trigger the rescale."""
    p = HandlingParams(m=1075.0, m_uf=37.5, m_ur=37.5, **CAR)

    assert p.m_s == pytest.approx(1000.0)
    assert (p.m_uf, p.m_ur) == (37.5, 37.5)


def test_a_total_that_leaves_no_sprung_mass_is_refused():
    with pytest.raises(ValueError, match="unsprung"):
        HandlingParams(m=200.0, m_uf=100.0, m_ur=100.0, **CAR)


def test_the_default_car_is_unchanged():
    p = HandlingParams()

    assert (p.m, p.m_s, p.m_uf, p.m_ur) == (1200.0, 1000.0, 100.0, 100.0)
