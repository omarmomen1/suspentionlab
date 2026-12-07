"""The product's dynamic lap path applies exactly one tire calibration, from one place.

Regression guard for a real gap: the dynamic path applied no calibration at all, so the
product simulated at the uncalibrated nominal while the published validation numbers came
from a calibrated model.

This file does not assert which calibrated value should ship. That is an owner decision;
see docs/calibration_base_reconciliation.md.

Scope note: ``apply_tire_calibration`` lives in src/suspensionlab/physics/dynamic_lap_sim.py,
one of the 81 protected physics files. It used to scale a hardcoded 15.0 nominal, which was the
default pKy1 until that default moved to 48.0 for the peak-slip-angle correction; it now scales
the model's own default, so the calibration cannot drift away from the coefficient set again.
"""

import pytest

from suspensionlab.backend.api.routes import lap_sim_routes
from suspensionlab.backend.api.routes.lap_sim_routes import (
    PRODUCT_TIRE_CALIBRATION_DATASET,
    PRODUCT_TIRE_CALIBRATION_S_TIRE,
    PRODUCT_TIRE_CALIBRATION_VERSION,
    _build_dynamic_vehicle_params,
)
from suspensionlab.physics.dynamic_lap_sim import DynamicVehicleParams
from suspensionlab.physics.lap_sim import LapSimVehicle
from suspensionlab.physics.magic_formula import TireCoeffs

NOMINAL_PKY1 = 48.0


def _params() -> DynamicVehicleParams:
    return _build_dynamic_vehicle_params(LapSimVehicle(), None)


def test_dynamic_path_applies_the_product_calibration_and_records_it():
    params = _params()

    assert params.tire_calibration.is_calibrated is True
    assert params.tire_calibration.s_tire == PRODUCT_TIRE_CALIBRATION_S_TIRE
    assert params.tire_calibration.calibration_version == PRODUCT_TIRE_CALIBRATION_VERSION
    assert params.tire_calibration.dataset_association == PRODUCT_TIRE_CALIBRATION_DATASET
    assert params.tire_coeffs.pKy1 == pytest.approx(
        NOMINAL_PKY1 * PRODUCT_TIRE_CALIBRATION_S_TIRE
    )


def test_every_default_is_identical_when_the_scale_is_nominal():
    """The property that makes this branch safe: at the nominal scale nothing moves.

    Every value the dynamic path produced before this change must be unchanged while the
    scale is 1.0, including pKy1, which the helper writes as the model's default * 1.0.
    """
    assert PRODUCT_TIRE_CALIBRATION_S_TIRE == 1.0

    params = _params()
    bare = DynamicVehicleParams()

    assert params.tire_coeffs.pKy1 == pytest.approx(bare.tire_coeffs.pKy1)
    assert params.tire_coeffs.pKy1 == pytest.approx(NOMINAL_PKY1)
    assert params.tire_coeffs.pKy2 == pytest.approx(bare.tire_coeffs.pKy2)
    assert params.tire_coeffs.pDy1 == pytest.approx(bare.tire_coeffs.pDy1)
    assert params.mass_kg == bare.mass_kg
    assert params.wheelbase_m == bare.wheelbase_m
    assert params.drivetrain_layout == bare.drivetrain_layout


def test_the_scale_is_applied_to_the_stiffness_in_effect(monkeypatch):
    """If a calibrated value is approved, it must land on the base in effect, not on a
    hardcoded nominal three layers down."""
    monkeypatch.setattr(lap_sim_routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.16)

    params = _params()

    assert params.tire_calibration.s_tire == pytest.approx(1.16)
    assert params.tire_coeffs.pKy1 == pytest.approx(NOMINAL_PKY1 * 1.16)


def test_recorded_scale_matches_the_applied_scale():
    params = _params()
    assert params.tire_calibration.s_tire == pytest.approx(
        params.tire_coeffs.pKy1 / NOMINAL_PKY1
    )


def test_nominal_defaults_are_the_base_the_doc_claims():
    assert TireCoeffs().pKy1 == pytest.approx(NOMINAL_PKY1)
    assert DynamicVehicleParams().tire_coeffs.pKy1 == pytest.approx(NOMINAL_PKY1)
