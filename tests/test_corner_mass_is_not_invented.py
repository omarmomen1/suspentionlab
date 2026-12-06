"""A quarter-car answer needs corner masses; the app does not supply its own.

Seven services filled a missing unsprung mass with 45.0 kg, two with 40.0 and one with
35.0, and sprung mass with 320.0, 350.0 or 300.0 kg. None of those is a measurement and
none was labelled, and one of them sets a pass/fail verdict the app shows: the tire-lift
constraint limit in `experiment_service` is 80 percent of static corner weight, so a wrong
corner mass moves the threshold a customer would ship a setup on.
"""
import pytest

from suspensionlab.backend.services.experiment_service import (
    check_engineering_constraints,
    evaluate_simulation_kpis,
)
from suspensionlab.physics.corner_mass import MissingCornerMass, resolve_corner_masses

SUPPLIED = {"m_s": 285.0, "m_u": 15.0}


def test_unsprung_mass_missing_is_named():
    with pytest.raises(MissingCornerMass) as raised:
        resolve_corner_masses({"m_s": 285.0})
    assert raised.value.missing == ("m_u",)
    assert "unsprung mass per corner (m_u)" in str(raised.value)


def test_both_masses_missing_are_named_together():
    with pytest.raises(MissingCornerMass) as raised:
        resolve_corner_masses({})
    assert raised.value.missing == ("m_s", "m_u")


def test_supplied_masses_are_returned_unchanged():
    assert resolve_corner_masses(SUPPLIED) == (285.0, 15.0)


def test_quarter_car_experiment_refuses_without_a_corner_mass():
    with pytest.raises(MissingCornerMass):
        evaluate_simulation_kpis({"k_s": 35000.0, "c": 2200.0, "k_t": 220000.0, "MR": 0.85})


def test_tire_load_margin_is_not_decided_from_an_invented_mass():
    # No masses: the constraint cannot be judged, so it must not be judged.
    with pytest.raises(MissingCornerMass):
        check_engineering_constraints({"k_s": 35000.0}, {"tire_load_variation_n": 3000.0})


def test_tire_load_margin_limit_follows_the_supplied_masses():
    light = {"m_s": 285.0, "m_u": 15.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85}
    heavy = {"m_s": 285.0, "m_u": 45.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85}
    _, light_rows = check_engineering_constraints(dict(light), {"tire_load_variation_n": 3000.0})
    _, heavy_rows = check_engineering_constraints(dict(heavy), {"tire_load_variation_n": 3000.0})
    light_limit = next(r for r in light_rows if r["constraint"] == "Tire Dynamic Normal Load Margin")["limit"]
    heavy_limit = next(r for r in heavy_rows if r["constraint"] == "Tire Dynamic Normal Load Margin")["limit"]
    assert light_limit != heavy_limit
