"""ApexSim must not predict cornering past the point where the car rolls over.

Reference is the rigid-body rollover threshold a_y/g = t / (2 h) with t the
narrower track and h the CG height. For the NHTSA-measured 1998 Honda Civic
(track 1.471 / 1.468 m, CG height 0.513 m) that is 1.4308 g, which agrees with
the measured static stability factor 1.431 in the same dataset. The values here
are hand-derived from those published numbers, not read off a solver run.
"""
from __future__ import annotations

import pytest

from suspensionlab.apexsim.lap_engine import _cap_lateral, _rollover_lateral_limit_g

G = 9.81
CIVIC = {"track_f": 1.471, "track_r": 1.468, "h": 0.513}


def test_limit_is_the_hand_derived_civic_threshold():
    limit_g = _rollover_lateral_limit_g(CIVIC) / G
    assert limit_g == pytest.approx(1.468 / (2.0 * 0.513), rel=1e-9)
    assert limit_g == pytest.approx(1.4308, abs=5e-4)


def test_above_the_threshold_is_clamped_and_reported():
    a_y, capped = _cap_lateral(CIVIC, 1.50 * G)
    assert capped is True
    assert a_y == pytest.approx(1.4308 * G, abs=1e-2)


def test_below_the_threshold_is_untouched():
    for g_load in (0.2, 1.0, 1.4):
        a_y, capped = _cap_lateral(CIVIC, g_load * G)
        assert capped is False
        assert a_y == pytest.approx(g_load * G, rel=1e-12)


def test_clamp_is_symmetric_in_both_turn_directions():
    left, capped_l = _cap_lateral(CIVIC, 1.9 * G)
    right, capped_r = _cap_lateral(CIVIC, -1.9 * G)
    assert capped_l and capped_r
    assert left == pytest.approx(-right, rel=1e-12)


def test_no_further_load_transfer_above_the_threshold():
    """Above the threshold the axle cannot take more roll moment: transfer saturates."""
    mass, h = 1143.8, 0.513
    limit = _rollover_lateral_limit_g(CIVIC)
    at_limit, _ = _cap_lateral(CIVIC, limit)
    beyond, _ = _cap_lateral(CIVIC, 1.5 * limit)
    transfer_limit = mass * at_limit * h / CIVIC["track_f"]
    transfer_beyond = mass * beyond * h / CIVIC["track_f"]
    assert transfer_beyond == pytest.approx(transfer_limit, rel=1e-12)
