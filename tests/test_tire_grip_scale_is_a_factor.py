"""A grip scale is a factor, so the neutral value is the identity and the ratio survives.

Both sites set the coefficients to 1.0 * scale, which made a scale of 1.0 run mu 1.0 against a 1.05
and 1.10 baseline: the lateral-longitudinal difference disappeared and a parsed .tir was overwritten.
The optimiser's copy was guarded on `!= 1.0`, so exactly 1.0 kept the defaults and 1.001 replaced
them - a 4.7 percent cliff at the neutral point, which reads as a discontinuity rather than a slope.
"""
import copy

import pytest

from suspensionlab.physics import setup_sweep
from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.shared.models import TireCoeffsSchema


def _vehicle():
    from suspensionlab.physics.lap_sim import LapSimVehicle

    return LapSimVehicle()


def test_the_neutral_scale_is_the_identity():
    vehicle = _vehicle()
    before = (vehicle.tire_coeffs.pDy1, vehicle.tire_coeffs.pDx1)
    setup_sweep._apply_parameter(vehicle, setup_sweep.SweepParameter.TIRE_MU_SCALE, 1.0, 1.0)
    assert (vehicle.tire_coeffs.pDy1, vehicle.tire_coeffs.pDx1) == before
    assert vehicle.tire_coeffs.pDy1 == pytest.approx(1.05)
    assert vehicle.tire_coeffs.pDx1 == pytest.approx(1.10)


def test_a_scale_preserves_the_lateral_longitudinal_ratio():
    vehicle = _vehicle()
    ratio_before = vehicle.tire_coeffs.pDy1 / vehicle.tire_coeffs.pDx1
    setup_sweep._apply_parameter(vehicle, setup_sweep.SweepParameter.TIRE_MU_SCALE, 1.5, 1.0)
    assert vehicle.tire_coeffs.pDy1 == pytest.approx(1.05 * 1.5)
    assert vehicle.tire_coeffs.pDx1 == pytest.approx(1.10 * 1.5)
    assert vehicle.tire_coeffs.pDy1 / vehicle.tire_coeffs.pDx1 == pytest.approx(ratio_before)


def test_a_scale_scales_what_the_vehicle_already_carries():
    """A parsed .tir's coefficients are the base, not 1.0."""
    vehicle = _vehicle()
    vehicle.tire_coeffs.pDy1 = 1.42
    vehicle.tire_coeffs.pDx1 = 1.30
    setup_sweep._apply_parameter(vehicle, setup_sweep.SweepParameter.TIRE_MU_SCALE, 1.25, 1.0)
    assert vehicle.tire_coeffs.pDy1 == pytest.approx(1.42 * 1.25)
    assert vehicle.tire_coeffs.pDx1 == pytest.approx(1.30 * 1.25)


def test_the_two_coefficient_definitions_agree_on_grip():
    """The same number lives in two files; this fails the moment they drift apart."""
    coeffs = TireCoeffs()
    schema = TireCoeffsSchema()
    assert coeffs.pDy1 == pytest.approx(schema.pDy1)
    assert coeffs.pDx1 == pytest.approx(schema.pDx1)
