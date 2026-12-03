"""The product's dynamic lap path applies exactly one tire calibration, and records its base.

Regression guard for two mistakes that were live in the repo:

1. The dynamic path applied no calibration at all, so the product simulated at the
   uncalibrated nominal while the published validation numbers came from a
   calibrated model.
2. ``apply_tire_calibration`` scaled a hardcoded 15.0 instead of the stiffness in
   effect, so a caller that supplied its own ``pKy1`` had it silently replaced.

Neither test asserts which calibrated value should ship. That is an owner decision;
see docs/calibration_base_reconciliation.md.
"""

import math

import pytest

from suspensionlab.backend.api.routes.lap_sim_routes import (
    PRODUCT_TIRE_CALIBRATION_DATASET,
    PRODUCT_TIRE_CALIBRATION_S_TIRE,
    PRODUCT_TIRE_CALIBRATION_VERSION,
    _build_dynamic_vehicle_params,
)
from suspensionlab.physics.dynamic_lap_sim import DynamicVehicleParams
from suspensionlab.physics.lap_sim import LapSimVehicle
from suspensionlab.physics.magic_formula import TireCoeffs

NOMINAL_PKY1 = 15.0


def _vehicle() -> LapSimVehicle:
    return LapSimVehicle()


def test_dynamic_path_applies_the_product_calibration_and_records_the_base():
    params = _build_dynamic_vehicle_params(_vehicle(), None)

    assert params.tire_calibration.is_calibrated is True
    assert params.tire_calibration.s_tire == PRODUCT_TIRE_CALIBRATION_S_TIRE
    assert params.tire_calibration.calibration_version == PRODUCT_TIRE_CALIBRATION_VERSION
    assert params.tire_calibration.dataset_association == PRODUCT_TIRE_CALIBRATION_DATASET

    # The base is recorded, and the effective stiffness is base * scale. This is the
    # property that stops a multiplier being moved between bases unnoticed.
    assert params.tire_calibration.base_pKy1 == pytest.approx(NOMINAL_PKY1)
    assert params.tire_coeffs.pKy1 == pytest.approx(NOMINAL_PKY1 * PRODUCT_TIRE_CALIBRATION_S_TIRE)


def test_calibration_scales_the_stiffness_in_effect_not_a_hardcoded_nominal():
    params = DynamicVehicleParams()
    params.tire_coeffs.pKy1 = 12.0

    params.apply_tire_calibration(s_tire=2.0, version="test_v1", dataset="test")

    assert params.tire_calibration.base_pKy1 == pytest.approx(12.0)
    assert params.tire_coeffs.pKy1 == pytest.approx(24.0)


def test_calibration_record_hash_distinguishes_bases():
    """The same scale on two different bases must not hash the same."""
    a = DynamicVehicleParams()
    a.apply_tire_calibration(s_tire=1.16, version="v1", dataset="d")

    b = DynamicVehicleParams()
    b.tire_coeffs.pKy1 = 20.0
    b.apply_tire_calibration(s_tire=1.16, version="v1", dataset="d")

    assert a.tire_calibration.parameter_hash != b.tire_calibration.parameter_hash
    assert math.isclose(a.tire_coeffs.pKy1, NOMINAL_PKY1 * 1.16, abs_tol=1e-9)
    assert math.isclose(b.tire_coeffs.pKy1, 20.0 * 1.16, abs_tol=1e-9)


def test_nominal_defaults_are_the_recorded_base():
    """The base recorded on the record must match the codebase nominal it claims."""
    assert TireCoeffs().pKy1 == pytest.approx(NOMINAL_PKY1)
    assert DynamicVehicleParams().tire_coeffs.pKy1 == pytest.approx(NOMINAL_PKY1)
    assert DynamicVehicleParams().tire_calibration.base_pKy1 == pytest.approx(NOMINAL_PKY1)
