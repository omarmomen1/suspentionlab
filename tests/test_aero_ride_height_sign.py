"""Independent sign check for the aero ride-height input of the 14-DOF solver.

Declared before running: with z positive UP (the convention of the corner
heights z_s = heave -/+ a,b * pitch used for the springs), a body that sits
LOWER than its reference must present a LOWER ride height to the aero map:
    rh_front_mm = ref_front_mm + 1000 * (heave - a * pitch)
    rh_rear_mm  = ref_rear_mm  + 1000 * (heave + b * pitch)
Tolerance: 1e-6 mm (exact arithmetic identity, evaluated on the state the
solver actually uses).  Also: at speed the settled body sinks (heave < 0), so
the ride height the aero map sees must be below the reference.
"""
import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DriverControls,
    DynamicLapSimulator,
    DynamicVehicleParams,
    DynamicVehicleState,
)


def _capture(state, ctrl):
    p = DynamicVehicleParams()
    sim = DynamicLapSimulator(p, dt_fixed_s=0.001)
    seen = []
    orig = p.aero_map.evaluate

    def spy(rh_f, rh_r, *a, **k):
        seen.append((rh_f, rh_r))
        return orig(rh_f, rh_r, *a, **k)

    p.aero_map.evaluate = spy
    sim.compute_derivatives(state, ctrl)
    return p, seen[-1]


def test_aero_ride_height_follows_body_height_and_pitch():
    u = 40.0
    base = dict(u_mps=u)
    for heave, pitch in [(-0.010, 0.0), (0.005, 0.0), (-0.010, 0.004), (0.0, -0.003)]:
        st = DynamicVehicleState(heave_z_s=heave, pitch_theta=pitch, **base)
        ctrl = DriverControls(throttle=0.0, brake=0.0, steering_deg=0.0, gear=5)
        p, (rh_f, rh_r) = _capture(st, ctrl)
        exp_f = max(5.0, p.ref_ride_height_front_mm + 1000.0 * (heave - p.a_m * pitch))
        exp_r = max(5.0, p.ref_ride_height_rear_mm + 1000.0 * (heave + p.b_m * pitch))
        assert rh_f == pytest.approx(exp_f, abs=1e-6)
        assert rh_r == pytest.approx(exp_r, abs=1e-6)


def test_sunk_body_sees_lower_ride_height():
    st = DynamicVehicleState(u_mps=40.0, heave_z_s=-0.010)
    ctrl = DriverControls(throttle=0.0, brake=0.0, steering_deg=0.0, gear=5)
    p, (rh_f, rh_r) = _capture(st, ctrl)
    assert rh_f < p.ref_ride_height_front_mm
    assert rh_r < p.ref_ride_height_rear_mm
