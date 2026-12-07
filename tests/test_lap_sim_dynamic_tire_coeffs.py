"""A tire coefficient supplied in the request must reach the 14-DOF dynamic solver.

The dynamic path built ``DynamicVehicleParams`` from mass, aero, powertrain and
suspension only, so ``tire_coeffs`` in the payload was accepted, mapped onto
``LapSimVehicle`` and then silently dropped: the user was simulated on the
nominal tire while the API reported success. That is a silent wrong answer, which
is worse than a missing feature.

These tests pin the behaviour in both directions: a supplied ``pKy1`` reaches the
solver, and an absent one falls back to the nominal explicitly.
"""

import pytest

from suspensionlab.backend.api.routes.lap_sim_routes import (
    VehicleInput,
    _build_dynamic_vehicle_params,
    _build_vehicle,
)
from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapSimulator,
    DynamicVehicleState,
    DriverControls,
)
from suspensionlab.physics.magic_formula import TireCoeffs

NOMINAL_PKY1 = 48.0


def _params(payload: dict):
    vehicle = _build_vehicle(VehicleInput(**payload))
    return _build_dynamic_vehicle_params(vehicle, VehicleInput(**payload))


def test_request_supplied_pky1_reaches_the_dynamic_params():
    params = _params({"tire_coeffs": {"pKy1": 21.5}})
    assert params.tire_coeffs.pKy1 == pytest.approx(21.5)


def test_request_supplied_pky1_reaches_the_solver():
    params = _params({"tire_coeffs": {"pKy1": 21.5}})
    sim = DynamicLapSimulator(params=params, dt_fixed_s=0.001)
    assert sim.tire_coeffs.pKy1 == pytest.approx(21.5)


def test_request_supplied_pky1_changes_the_simulated_response():
    """A stiffness change that reaches the solver must move the physics, not just a field."""
    stiff = DynamicLapSimulator(params=_params({"tire_coeffs": {"pKy1": 21.5}}), dt_fixed_s=0.001)
    soft = DynamicLapSimulator(params=_params({"tire_coeffs": {"pKy1": 12.0}}), dt_fixed_s=0.001)

    def _step(sim):
        state = DynamicVehicleState(u_mps=25.0)
        controls = DriverControls(steering_deg=20.0, throttle=0.2)
        out = None
        for _ in range(5):
            out = sim.step(state, controls)
        return out.yaw_rate_rads

    assert _step(stiff) != pytest.approx(_step(soft), rel=1e-6)


def test_absent_tire_coeffs_fall_back_to_the_nominal_explicitly():
    params = _params({})
    assert params.tire_coeffs.pKy1 == pytest.approx(TireCoeffs().pKy1)
    assert params.tire_coeffs.pKy1 == pytest.approx(NOMINAL_PKY1)


def test_unspecified_coefficient_keeps_the_nominal_rather_than_zero():
    """A partial coefficient set must not zero out the fields it did not name."""
    params = _params({"tire_coeffs": {"pKy1": 21.5}})
    nominal = TireCoeffs()
    assert params.tire_coeffs.pKy2 == pytest.approx(nominal.pKy2)
    assert params.tire_coeffs.pDy1 == pytest.approx(nominal.pDy1)
