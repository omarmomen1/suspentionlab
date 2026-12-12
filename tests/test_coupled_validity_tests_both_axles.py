"""
tests/test_coupled_validity_tests_both_axles.py
===============================================
The coupled validity assessment has to test the axle that is actually low.

suspension_aero_coupling.CoupledVehicleModel.solve marks a converged state EXTRAPOLATED when it sits
outside the aero map's declared ride-height box, but the condition was `elif rh_f < 20.0`: the front
only, and only the floor. A state at 29.35 mm front and 9.35 mm rear comes back MODEL_SUPPORTED,
which makes the optimiser's aero_validity score 1.0 and lets a candidate read as inside a domain it
is outside. The map's own check_bounds tests both axles at both ends; the coupled assessment tested
one end of one axle, which is how the two drifted apart.

Measured on master d4ddd4c8 with the configuration below: front 29.35 mm, rear 9.35 mm,
MODEL_SUPPORTED.

The second test is the one that keeps the fix honest: a state inside the box must stay supported.
The bug is that a low rear slips through, not that the check is too strict.
"""
from suspensionlab.physics.suspension_aero_coupling import (
    ActiveAeroMode,
    CoupledVehicleModel,
    MultidimensionalAeroMap,
    SuspensionConfig,
)
from suspensionlab.physics.lap_sim import MassProperties
from suspensionlab.physics.validity import PhysicsValidityStatus


def _solve(k_spring_front, k_spring_rear, rh_front, rh_rear, v):
    mp = MassProperties(total_mass=800.0, wheelbase=2.7, track_front=1.6, track_rear=1.6)
    sus = SuspensionConfig(
        k_spring_front=k_spring_front,
        k_spring_rear=k_spring_rear,
        ride_height_front=rh_front,
        ride_height_rear=rh_rear,
    )
    aero = MultidimensionalAeroMap(cl_base=3.2, cd_base=1.1)
    model = CoupledVehicleModel(mp, aero, sus, tol=0.05, max_iter=25, relaxation_alpha=0.5)
    state = model.solve(v=v, ax=0.0, ay=0.0, active_aero_mode=ActiveAeroMode.Z_MODE)
    return state, aero


def test_a_low_rear_axle_is_not_supported():
    """Rear 9.4 mm against a 20 mm declared floor, front fine: the state is outside the box."""
    state, aero = _solve(150000.0, 25000.0, 50.0, 30.0, 45.0)

    assert state.rh_front_mm >= aero.rh_min_mm, state.rh_front_mm
    assert state.rh_rear_mm < aero.rh_min_mm, state.rh_rear_mm
    assert state.validity_record is not None
    assert state.validity_record.status is not PhysicsValidityStatus.MODEL_SUPPORTED
    assert state.validity_record.status is PhysicsValidityStatus.EXTRAPOLATED
    joined = " ".join(state.validity_record.warnings).lower()
    assert "rear" in joined, state.validity_record.warnings


def test_a_state_inside_the_box_stays_supported():
    """Front 39.3 mm, rear 26.3 mm: inside the box on both axles, and it must stay supported."""
    state, aero = _solve(200000.0, 20000.0, 45.0, 32.0, 28.0)

    assert aero.rh_min_mm <= state.rh_front_mm <= aero.rh_max_mm, state.rh_front_mm
    assert aero.rh_min_mm <= state.rh_rear_mm <= aero.rh_max_mm, state.rh_rear_mm
    assert state.validity_record is not None
    assert state.validity_record.status is PhysicsValidityStatus.MODEL_SUPPORTED


def test_the_front_floor_is_still_caught():
    """The case that already worked, kept so the fix cannot quietly drop it."""
    state, aero = _solve(35000.0, 45000.0, 28.0, 50.0, 28.0)

    assert state.rh_front_mm < aero.rh_min_mm, state.rh_front_mm
    assert state.validity_record.status is PhysicsValidityStatus.EXTRAPOLATED
    assert any("20.0 mm" in w for w in state.validity_record.warnings), state.validity_record.warnings
