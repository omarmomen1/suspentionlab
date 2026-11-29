"""3D track and rack-sweep proofs: closed-form vertical load, symmetry, motion ratio, roll centre."""

import math

import numpy as np
import pytest

from suspensionlab.apexsim.rack_kinematics import (
    Hardpoint,
    RackSweepKinematics,
    reference_front_corner,
    reference_front_kinematics,
)
from suspensionlab.apexsim.track_3d import (
    GRAVITY,
    Track3D,
    elevation_circuit,
    flat_skidpad,
)


def test_skidpad_curvature_and_length_are_exact():
    radius = 40.0
    track = flat_skidpad(radius)
    assert track.length_m == pytest.approx(2 * math.pi * radius, rel=1e-12)
    assert np.allclose(track.kappa_horiz, 1.0 / radius, rtol=0, atol=1e-15)
    assert np.allclose(track.kappa_vert, 0.0, atol=1e-15)


def test_vertical_load_matches_closed_form_to_1e_9():
    n = 200
    kappa_vert = 0.002  # 1/m compression
    track = Track3D.from_channels(
        name="flat with constant vertical curvature",
        s=np.arange(n) * 2.0,
        x=np.arange(n) * 2.0,
        y=np.zeros(n),
        z=np.zeros(n),
        grade=np.zeros(n),
        kappa_horiz=np.zeros(n),
        kappa_vert=np.full(n, kappa_vert),
        source_ref="test fixture",
    )
    mass = 300.0
    speed = 30.0
    expected = mass * (GRAVITY + speed * speed * kappa_vert)
    measured = track.vertical_load(speed, mass, cla_m2=0.0)
    assert np.allclose(measured, expected, rtol=1e-9, atol=1e-9)

    # a crest unloads: negative curvature reduces the load by m v^2 kappa
    crest = track.az_effective(0.0) - speed * speed * kappa_vert
    assert crest[0] == pytest.approx(GRAVITY - speed * speed * kappa_vert, rel=1e-12)


def test_crest_zero_load_speed_is_exact():
    track = elevation_circuit()
    crest = track.peak_crest_node()
    theta = float(track.theta[crest])
    kappa = abs(float(track.kappa_vert[crest]))
    speed = math.sqrt(GRAVITY * math.cos(theta) / kappa)
    assert track.az_effective(speed)[crest] == pytest.approx(0.0, abs=1e-9)
    assert track.wheels_airborne(speed * 1.05)[crest]


def test_downforce_scales_with_speed_squared():
    track = flat_skidpad()
    low = track.downforce(20.0, 2.0)
    high = track.downforce(40.0, 2.0)
    assert np.allclose(high, 4.0 * low, rtol=1e-12)


def test_rack_sweep_is_exactly_symmetric_left_to_right():
    rack = reference_front_kinematics()
    for travel in (-0.02, -0.01, 0.0, 0.01, 0.02):
        right = rack.pose(travel, 0.0, "right")
        left = rack.pose(travel, 0.0, "left")
        assert right.camber_rad == pytest.approx(-left.camber_rad, abs=1e-12)
        assert right.motion_ratio == pytest.approx(left.motion_ratio, rel=1e-12)
        assert right.roll_center_height_m == pytest.approx(left.roll_center_height_m, abs=1e-12)
        assert right.steer_rad == pytest.approx(-left.steer_rad, abs=1e-12)


def test_motion_ratio_is_bounded_and_smooth():
    rack = reference_front_kinematics()
    travels = np.linspace(-0.03, 0.03, 25)
    ratios = np.array([rack.motion_ratio(float(t)) for t in travels])
    assert np.all(ratios > 0.0)
    assert np.all(ratios < 2.0)
    steps = np.abs(np.diff(ratios))
    assert np.max(steps) < 0.05, "motion ratio must vary smoothly with travel"


def test_parallel_equal_length_arms_put_the_roll_centre_on_the_ground(parallel_arm_corner):
    rack = RackSweepKinematics(
        parallel_arm_corner,
        label="parallel arms",
        wheelbase_m=1.5,
        track_width_m=1.2,
        camber_static_rad=0.0,
        bumpstop_travel_m=0.03,
        bumpstop_clearance_static_m=0.025,
        provenance=reference_front_kinematics().provenance,
        source_ref="test fixture",
    )
    assert rack.roll_center_height(0.0) == pytest.approx(0.0, abs=1e-9)


def test_scrub_radius_is_zero_when_the_kingpin_hits_the_contact_patch():
    base = reference_front_corner()
    lower = base.lower_outer
    upper = base.upper_outer
    t = (base.contact_patch.z - lower.z) / (upper.z - lower.z)
    ground_y = lower.y + t * (upper.y - lower.y)
    shifted = type(base)(
        lower_inner_front=base.lower_inner_front,
        lower_inner_rear=base.lower_inner_rear,
        lower_outer=base.lower_outer,
        upper_inner_front=base.upper_inner_front,
        upper_inner_rear=base.upper_inner_rear,
        upper_outer=base.upper_outer,
        tie_rod_inner=base.tie_rod_inner,
        tie_rod_outer=base.tie_rod_outer,
        wheel_center=base.wheel_center,
        contact_patch=Hardpoint(base.contact_patch.x, ground_y, base.contact_patch.z),
        spring_chassis=base.spring_chassis,
        spring_lower=base.spring_lower,
        bumpstop_contact=base.bumpstop_contact,
    )
    rack = RackSweepKinematics(
        shifted,
        label="zero scrub",
        wheelbase_m=1.55,
        track_width_m=1.2,
        camber_static_rad=0.0,
        bumpstop_travel_m=0.03,
        bumpstop_clearance_static_m=0.03,
        provenance=reference_front_kinematics().provenance,
        source_ref="test fixture",
    )
    assert rack.scrub_radius(0.0) == pytest.approx(0.0, abs=1e-9)


def test_bumpstop_clearance_reaches_zero_at_the_stop():
    rack = reference_front_kinematics()
    assert rack.bumpstop_clearance(0.0) == pytest.approx(rack.bumpstop_clearance_static_m)
    assert rack.bumpstop_clearance(rack.bumpstop_clearance_static_m) == pytest.approx(0.0, abs=1e-12)


def test_ackermann_percentage_is_positive_for_converging_arms():
    rack = reference_front_kinematics()
    percent = rack.ackermann_percent(0.02)
    assert math.isfinite(percent)
    assert percent > 0.0
    assert rack.ackermann_percent(0.0) == 0.0
