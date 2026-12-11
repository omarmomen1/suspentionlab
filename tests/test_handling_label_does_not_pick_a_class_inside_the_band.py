"""A gradient the diagram cannot resolve must not be reported as a steer class.

The handling diagram classifies each operating point by a fixed +/-0.3 deg/g band: above it
UNDERSTEER, below it OVERSTEER, and everything inside it used to read NEUTRAL_STEER. That last
branch named a class for a value the diagram cannot resolve, and it is what let a car with a
measured +1.33 deg/g gradient read as neutral: the model put its own gradient at -0.23 deg/g,
the band swallowed it, and the page printed a definite verdict on a car that understeers.

The band is not the defect, and this file pins it, so it cannot be widened or narrowed to make
a particular car read correctly. What changes is what the diagram says inside it: the gradient
and the band, and no steer class.

Behavioural: every assertion reads the diagram's own output for two cars, one whose gradient
sits inside the band and one whose gradient sits outside it.
"""
from __future__ import annotations

import pytest

from suspensionlab.physics import handling_analysis as ha
from suspensionlab.physics import handling_model as hm

BAND = 0.3

# A 2020 kg car on a 2.60 m wheelbase with equal front and rear cornering stiffness on the
# default tyre set. Its gradient comes out inside the band, which is the case that used to be
# labelled NEUTRAL_STEER.
INSIDE_BAND = dict(
    m=2020.0, m_s=1800.0, m_uf=60.0, m_ur=60.0, I_z=3600.0, a=1.30, b=1.30,
    tw_f=1.63, tw_r=1.62, h_cg_s=0.52, K_spring_f=24000.0, K_spring_r=26000.0,
    K_arb_f=12000.0, K_arb_r=8000.0, C_damper_f=1800.0, C_damper_r=1600.0,
    C_d=0.32, C_l=0.0, frontal_area=2.2,
)

# A 1144 kg car on a 2.62 m wheelbase with the front axle loaded to 0.604 of the weight. Its
# gradient comes out outside the band, and it must keep being labelled UNDERSTEER.
OUTSIDE_BAND = dict(
    m=1143.8, m_s=1063.8, m_uf=40.0, m_ur=40.0, I_z=1785.0, a=1.035, b=1.586,
    tw_f=1.471, tw_r=1.468, h_cg_s=0.513, h_cg_uf=0.3, h_cg_ur=0.3,
    K_spring_f=22000.0, K_spring_r=20000.0, K_arb_f=12000.0, K_arb_r=6000.0,
    C_damper_f=1600.0, C_damper_r=1250.0, C_d=0.63 / 1.9, C_l=0.0, frontal_area=1.9,
)

CLASSES = {"UNDERSTEER", "OVERSTEER", "NEUTRAL_STEER"}


def _diagram(params):
    return ha.compute_handling_diagram(
        hm.HandlingParams(**params), speed_kph=100.0, max_ay_g=1.0, n_points=11
    )


def test_the_band_is_the_value_the_diagram_has_always_used():
    """Pinned so nobody widens or narrows it to make one car read the way they expect."""
    assert ha.KUS_CLASS_BAND_DEG_PER_G == pytest.approx(BAND)


def test_a_gradient_inside_the_band_is_not_given_a_steer_class():
    d = _diagram(INSIDE_BAND)
    kus = d["kus_linear_deg_per_g"]
    assert abs(kus) <= BAND, "this car must sit inside the band for the test to mean anything"
    assert d["kus_class"] == "INDETERMINATE"
    assert d["kus_class_conclusive"] is False
    assert d["kus_class_band_deg_per_g"] == pytest.approx(BAND)

    verdict = d["kus_class_verdict"]
    assert f"{kus:+.3f}" in verdict, "the verdict has to print the gradient it measured"
    assert f"{BAND:.2f}" in verdict, "the verdict has to print the band it cannot resolve"
    assert "does not assign a steer class" in verdict


def test_no_point_inside_the_band_asserts_a_steer_class():
    d = _diagram(INSIDE_BAND)
    inside = [p for p in d["points"] if abs(p["kus_deg_per_g"]) <= BAND]
    assert inside, "the fixture must produce at least one point inside the band"
    for p in inside:
        assert p["state"] not in CLASSES, (
            f"point at ay={p['ay_g']} g, kus={p['kus_deg_per_g']:+.3f} deg/g asserts {p['state']} "
            f"for a gradient inside the {BAND} deg/g band"
        )
        # Saturation is a supported claim about that point and keeps its own label; a steer
        # class is not supported by a gradient inside the band.
        assert p["state"] in {"INDETERMINATE", "FRONT_SATURATED", "REAR_SATURATED"}
        assert p["kus_class_band_deg_per_g"] == pytest.approx(BAND)


def test_a_gradient_outside_the_band_keeps_its_class():
    d = _diagram(OUTSIDE_BAND)
    kus = d["kus_linear_deg_per_g"]
    assert kus > BAND, "this car must sit outside the band for the test to mean anything"
    assert d["kus_class"] == "UNDERSTEER"
    assert d["kus_class_conclusive"] is True
    assert "understeers" in d["kus_class_verdict"]
    assert f"{kus:+.3f}" in d["kus_class_verdict"]


def test_neutral_steer_is_never_emitted_as_a_class():
    """The string that named an unresolvable value is gone from both cars' output."""
    for params in (INSIDE_BAND, OUTSIDE_BAND):
        d = _diagram(params)
        states = {p["state"] for p in d["points"]}
        assert "NEUTRAL_STEER" not in states
        assert d["kus_class"] != "NEUTRAL_STEER"
