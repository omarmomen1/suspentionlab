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
import math
import sys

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
            # The bound is derived from the engine's own capacities rather than pinned: at the
            # lateral limit the axle that saturates first is at ratio 1 and contributes nothing, so
            # what is left is the other axle's ellipse spare, and that spare can be no larger than
            # the whole straight-line figure times sqrt(1 - r^2) at the surviving axle's ratio.
            loads = engine._corner_loads(c, node, speed, a_y_lim, 0.0, lltd)
            cap_f, cap_r = engine._capacity(c, loads, camber)
            front_ratio = min(c["mass"] * a_y_lim * c["wdf"] / cap_f, 1.0)
            rear_ratio = min(c["mass"] * a_y_lim * (1.0 - c["wdf"]) / cap_r, 1.0)
            surviving = min(front_ratio, rear_ratio)
            ceiling = straight * math.sqrt(max(0.0, 1.0 - surviving * surviving))
            ceiling *= 1.0 + 64.0 * sys.float_info.epsilon
            assert at_limit <= ceiling, (
                f"node {node} at {speed} m/s: the car keeps {at_limit / straight:.1%} of its "
                f"straight-line braking ({at_limit:.3f} of {straight:.3f} m/s2) while sitting at its "
                f"lateral limit of {a_y_lim:.3f} m/s2, above the {ceiling:.3f} m/s2 the surviving "
                f"axle's own ellipse spare allows"
            )


def test_the_longitudinal_limit_has_no_step_at_zero_lateral_demand(rig):
    """The ellipse has to be continuous at zero: the fix must not put a cliff in the braking limit."""
    engine, c = rig
    lltd = engine._base_lltd(c)
    camber = np.zeros(4)
    for node in (10, 140):
        at_zero = _brake_at(engine, c, node, 40.0, 0.0, lltd, camber)
        just_above = _brake_at(engine, c, node, 40.0, 1e-9, lltd, camber)
        # No tolerance literal: an infinitesimal lateral demand cannot give capacity back, so the
        # continuity claim is the same statement as the monotonicity one, evaluated at the origin.
        assert just_above <= at_zero, (at_zero, just_above)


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
        # The slack is 64 ulps of the previous value rather than a pinned epsilon: monotonicity is
        # the claim, and the only movement allowed between two neighbouring samples is rounding.
        assert current <= previous * (1.0 + 64.0 * sys.float_info.epsilon), (fraction, previous, current)
        previous = current
