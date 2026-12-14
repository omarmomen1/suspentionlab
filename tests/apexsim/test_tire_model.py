"""Pacejka parser and Magic Formula proofs: stiffness derivative, load sensitivity, symmetry."""

import math

import numpy as np
import pytest

from suspensionlab.apexsim.tire_model import (
    MFVersion,
    TireModel,
    TireParseError,
    parse_tir,
    reference_tires,
)
from suspensionlab.apexsim.truth_registry import Provenance

TIR_52 = """
[MDI_HEADER]
FILE_TYPE = 'tir'
[MODEL]
FITTYP = 52
[VERTICAL]
FNOMIN = 2000.0
[LATERAL_COEFFICIENTS]
PCY1 = 1.4
PDY1 = 1.3
PDY2 = -0.12
PKY1 = -16.0
PKY2 = 0.8
PEY1 = -0.3
[LONGITUDINAL_COEFFICIENTS]
PCX1 = 1.45
PDX1 = 1.25
PDX2 = -0.1
PKX1 = -18.0
"""

TIR_61 = """
[MODEL]
FITTYP = 61
[VERTICAL]
FNOMIN = 4000 [N]
[LATERAL_COEFFICIENTS]
PCY1 = 1.6
PDY1 = 1.5
PDY2 = -0.1
PDY3 = -2.0
PKY1 = -20.0
PKY2 = 0.4
PEY1 = -0.4
[LONGITUDINAL_COEFFICIENTS]
PCX1 = 1.5
PDX1 = 1.4
PDX2 = -0.09
PKX1 = -22.0
[SCALING_COEFFICIENTS]
LCY = 1.0
LMUY = 1.0
"""


def test_parses_mf52_and_mf61():
    assert parse_tir(TIR_52).version is MFVersion.MF_52
    assert parse_tir(TIR_61).version is MFVersion.MF_61
    assert parse_tir(TIR_61).numbers["FNOMIN"] == 4000.0


def test_missing_coefficient_is_loud():
    with pytest.raises(TireParseError):
        parse_tir("[VERTICAL]\nFNOMIN = 2000\n[LATERAL_COEFFICIENTS]\nPCY1 = 1.4\n")


def test_cornering_stiffness_matches_central_derivative():
    tire = TireModel.from_tir(TIR_61, tire_id="t61", source_ref="test file")
    for load in (2000.0, 4000.0, 6000.0):
        analytic = tire.cornering_stiffness(load)
        numeric = tire.cornering_stiffness_numeric(load)
        assert analytic > 0.0
        assert analytic == pytest.approx(numeric, rel=1e-6)


def test_cornering_stiffness_follows_pac2002_at_nominal_load():
    """PAC2002: PKY1 is the asymptote, not the stiffness at nominal load.

    This used to assert Ky(FNOMIN) == |PKY1| * FNOMIN exactly. That identity is an algebraic
    property of the exponential form fz0*|PKY1|*(1 + PKY2*dfz)*exp(PKY3*dfz) the model no
    longer uses, not a physical fact. The standard form is
    Ky = fz0*|PKY1|*sin(2*atan(Fz/(PKY2*fz0))), so at nominal load the factor is
    sin(2*atan(1/PKY2)) and the stiffness is below the asymptote.
    """
    parsed = parse_tir(TIR_52)
    tire = TireModel.from_tir(TIR_52, tire_id="t52", source_ref="test file")
    fz0 = parsed.numbers["FNOMIN"]
    pky2 = parsed.numbers["PKY2"]
    expected = abs(parsed.numbers["PKY1"]) * fz0 * math.sin(2.0 * math.atan(1.0 / pky2))
    assert tire.cornering_stiffness(fz0) == pytest.approx(expected, rel=1e-12)


def test_load_sensitivity_is_negative_and_analytic():
    tire = TireModel.from_tir(TIR_61, tire_id="t61", source_ref="test file")
    h = 1e-3
    numeric = (tire.mu_y(4000.0 + h) - tire.mu_y(4000.0 - h)) / (2 * h)
    assert tire.load_sensitivity(4000.0) < 0.0
    assert tire.load_sensitivity(4000.0) == pytest.approx(numeric, rel=1e-6)


def test_pure_lateral_is_odd_and_zero_at_zero_slip():
    tire = TireModel.from_tir(TIR_61, tire_id="t61", source_ref="test file")
    assert tire.lateral_force(0.0, 4000.0) == pytest.approx(0.0, abs=1e-9)
    for alpha in (0.01, 0.05, 0.1):
        assert tire.lateral_force(-alpha, 4000.0) == pytest.approx(
            -tire.lateral_force(alpha, 4000.0), rel=1e-12
        )


def test_combined_slip_recovers_pure_slip_and_respects_the_ellipse():
    tire = TireModel.from_tir(TIR_61, tire_id="t61", source_ref="test file")
    fz = 4000.0
    fx_pure = tire.longitudinal_force(0.08, fz)
    fy_pure = tire.lateral_force(0.08, fz)
    fx, fy = tire.combined_force(0.0, 0.08, fz)
    assert fx == pytest.approx(fx_pure, rel=1e-12)
    assert fy == pytest.approx(0.0, abs=1e-9)
    fx, fy = tire.combined_force(0.08, 0.0, fz)
    assert fy == pytest.approx(fy_pure, rel=1e-12)

    fx_cap, fy_cap = tire.friction_ellipse(fz)
    for alpha in np.linspace(-0.2, 0.2, 9):
        for kappa in np.linspace(-0.2, 0.2, 9):
            fx, fy = tire.combined_force(float(alpha), float(kappa), fz)
            assert math.hypot(fx / fx_cap, fy / fy_cap) <= 1.0 + 1e-12


def test_reference_tires_are_labelled_assumed_reference_baselines():
    """The class-typical sets are our own numbers, so they must not claim a published source.

    The third set, ref-pac2006-235-60r16, is published data and is checked in
    test_reference_tires_claim_no_source.py.
    """
    tires = reference_tires()
    assert set(tires) == {
        "ref-fsae-10in-slick",
        "ref-gt3-18in-slick",
        "ref-pac2006-235-60r16",
    }
    for tire_id in ("ref-fsae-10in-slick", "ref-gt3-18in-slick"):
        tire = tires[tire_id]
        assert tire.provenance is Provenance.ASSUMED_DEFAULT
        assert tire.source_ref
        assert "not a fit" in tire.source_ref.lower()
    # A curve-shape sanity check, for every shipped set: the peak is near the peak friction.
    for tire in tires.values():
        peak = tire.lateral_capacity(tire.fz0)
        assert peak > 0.9 * tire.mu_y(tire.fz0) * tire.fz0
