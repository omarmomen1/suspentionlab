"""
tests/apexsim/test_friction_ellipse_uses_corner_capacity.py
==========================================================
The friction ellipse is a per-tyre constraint, so the demand on a corner has to be normalised by
that corner's own capacity.

_longitudinal_limit built the lateral demand per corner (mass * a_y * 0.5 * wdf) and divided it by
capacity[0] or capacity[1], the sum of both tyres on the axle. Per-corner demand over per-axle
capacity makes the ellipse roughly half as strong as it is: measured on the gt3 reference car, at
the point of peak cornering the tyre kept 72% of its longitudinal grip, and the car could still
brake at 85% of its straight-line rate while sitting at its lateral limit. After the fix that figure
is 16.4%.

These tests assert the physics rather than a lap time, because the lap time is what a golden file
records and the physics is what a lap time cannot tell you. The bound in the first test is a
conservative floor rather than the expected value - a tyre at its lateral limit should retain
essentially no longitudinal capacity - and the measured figure is quoted beside it so the gap
between the two is visible rather than hidden.
"""
import numpy as np
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import silverstone_gp


@pytest.fixture(scope="module")
def rig():
    tires = reference_tires()
    rack = reference_front_kinematics()
    track = silverstone_gp()
    manifest = vehicle_presets()["preset-gt3-1300kg"]
    engine = ApexLapEngine(track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id], rack, LapConfig())
    return engine, engine._constants(manifest)


def _brake_at(engine, c, node, speed, a_y, lltd, camber):
    return engine._longitudinal_limit(c, node, speed, a_y, lltd, camber, True)


def test_at_the_lateral_limit_the_car_cannot_still_brake_at_its_straight_line_rate(rig):
    """A car sitting at its cornering limit has almost no longitudinal capacity left.

    Measured on master before the fix: 84.7% of the straight-line braking rate was still available
    at the lateral limit. After: 16.4%. The 75% floor is deliberately conservative - it is not the
    expected value, it is the largest figure a tyre at its lateral limit could plausibly leave, and
    the message prints the measured ratio so a smaller one is visible rather than merely allowed.
    """
    engine, c = rig
    lltd = engine._base_lltd(c)
    camber = np.zeros(4)
    for node in (10, 140):
        for speed in (40.0, 60.0):
            a_y_lim = engine._lateral_limit(c, node, speed, lltd, camber)
            straight = _brake_at(engine, c, node, speed, 0.0, lltd, camber)
            at_limit = _brake_at(engine, c, node, speed, a_y_lim, lltd, camber)
            ratio = at_limit / straight
            assert ratio < 0.75, (
                f"node {node} at {speed} m/s: the car keeps {ratio:.1%} of its straight-line braking "
                f"({at_limit:.3f} of {straight:.3f} m/s2) while sitting at its lateral limit of "
                f"{a_y_lim:.3f} m/s2 - the ellipse is not binding on the tyre that is at capacity"
            )


def test_the_longitudinal_limit_has_no_step_at_zero_lateral_demand(rig):
    """The ellipse has to be continuous at zero: the fix must not put a cliff in the braking limit."""
    engine, c = rig
    lltd = engine._base_lltd(c)
    camber = np.zeros(4)
    for node in (10, 140):
        at_zero = _brake_at(engine, c, node, 40.0, 0.0, lltd, camber)
        just_above = _brake_at(engine, c, node, 40.0, 1e-9, lltd, camber)
        assert just_above == pytest.approx(at_zero, rel=1e-9), (at_zero, just_above)


def test_the_longitudinal_limit_falls_monotonically_with_lateral_demand(rig):
    """More lateral demand can only take longitudinal capacity away, never give it back."""
    engine, c = rig
    lltd = engine._base_lltd(c)
    camber = np.zeros(4)
    node = 10
    a_y_lim = engine._lateral_limit(c, node, 40.0, lltd, camber)
    previous = _brake_at(engine, c, node, 40.0, 0.0, lltd, camber)
    for fraction in (0.25, 0.5, 0.75, 1.0):
        current = _brake_at(engine, c, node, 40.0, fraction * a_y_lim, lltd, camber)
        assert current <= previous + 1e-9, (fraction, previous, current)
        previous = current
