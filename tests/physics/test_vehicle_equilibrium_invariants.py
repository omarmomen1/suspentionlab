"""Load transfer has to satisfy the moment balance that produced it.

Two things are checked here, and neither needs a dataset or a tyre model.

The first is statics. A car in a steady turn has one lateral force at the centre of
gravity, acting at height h, and four vertical reactions at the ground. Taking moments
about the roll axis gives, for one axle,

    (outer - inner) * t/2 = lltd * M * a_y * h      ->      (outer - inner) = 2 * lltd * M * a_y * h / t

The factor two is the whole content of this file. lap_sim on master computes
``dFz = lltd * M * a_y * h / t`` and applies it as plus and minus ``dFz / 2`` per wheel,
which leaves the axle difference at ``dFz`` and reports half of the transfer the moment
balance requires. Longitudinal transfer in the same function does not have the bug
(``M * a_x * h / L`` is applied in full), which is why the two identities look different
below and why the longitudinal one passes on master while the lateral one does not.

The second is that transfer moves load and does not create it: the four corner loads sum
to the weight whatever the lateral and longitudinal accelerations are.

Every expected value below is derived from the vehicle's own mass, geometry and roll
stiffness, so nothing here is fitted and nothing depends on a measured dataset.
"""
from __future__ import annotations

import pytest

from suspensionlab.physics import lap_sim as ls

# A synthetic car with round numbers, so the expected values can be checked by hand.
MASS_KG = 1200.0
CG_HEIGHT_M = 0.52
WHEELBASE_M = 2.60
FRONT_AXLE_TO_CG_M = 1.04
TRACK_FRONT_M = 1.50
TRACK_REAR_M = 1.50
G = 9.81


def _vehicle() -> "ls.LapSimVehicle":
    mp = ls.MassProperties(
        total_mass=MASS_KG,
        h_cog=CG_HEIGHT_M,
        wheelbase=WHEELBASE_M,
        cog_dist_front=FRONT_AXLE_TO_CG_M,
        track_front=TRACK_FRONT_M,
        track_rear=TRACK_REAR_M,
    )
    return ls.LapSimVehicle(mass_props=mp)


def _lltd(vehicle) -> float:
    """Front share of the roll moment, taken from the vehicle's own roll stiffnesses."""
    k_front = vehicle.suspension.roll_stiffness_front(TRACK_FRONT_M)
    k_rear = vehicle.suspension.roll_stiffness_rear(TRACK_REAR_M)
    assert k_front > 0.0 and k_rear > 0.0, "roll stiffnesses must be positive for this test to mean anything"
    return k_front / (k_front + k_rear)


def test_static_corner_loads_sum_to_the_weight():
    vehicle = _vehicle()
    fl, fr, rl, rr = vehicle.wheel_loads(0.0, 0.0, 0.0)
    assert fl + fr + rl + rr == pytest.approx(MASS_KG * G, rel=1e-12)
    assert fl == pytest.approx(fr, rel=1e-12), "a symmetric car at rest has equal left and right front loads"


@pytest.mark.parametrize("ay", [1.0, 5.0, 9.81])
def test_lateral_transfer_across_an_axle_is_twice_the_roll_moment_over_track(ay):
    """(outer - inner) = 2 * lltd * M * a_y * h / t, the moment balance, not half of it."""
    vehicle = _vehicle()
    lltd = _lltd(vehicle)
    fl, fr, rl, rr = vehicle.wheel_loads(0.0, 0.0, ay)

    expected_front = 2.0 * lltd * MASS_KG * ay * CG_HEIGHT_M / TRACK_FRONT_M
    expected_rear = 2.0 * (1.0 - lltd) * MASS_KG * ay * CG_HEIGHT_M / TRACK_REAR_M

    assert fr - fl == pytest.approx(expected_front, rel=1e-9), (
        f"front axle difference {fr - fl:.1f} N at {ay:.2f} m/s2, moment balance requires "
        f"{expected_front:.1f} N (half of it is the lap_sim defect this test exists for)"
    )
    assert rr - rl == pytest.approx(expected_rear, rel=1e-9), (
        f"rear axle difference {rr - rl:.1f} N at {ay:.2f} m/s2, moment balance requires {expected_rear:.1f} N"
    )


def test_whole_car_transfer_is_the_roll_moment_over_the_track():
    """With equal tracks the two axle differences must add up to 2 * M * a_y * h / t."""
    vehicle = _vehicle()
    ay = 6.0
    fl, fr, rl, rr = vehicle.wheel_loads(0.0, 0.0, ay)
    whole_car = (fr - fl) + (rr - rl)
    assert whole_car == pytest.approx(2.0 * MASS_KG * ay * CG_HEIGHT_M / TRACK_FRONT_M, rel=1e-9)


@pytest.mark.parametrize("ay", [2.0, 9.81])
def test_lateral_transfer_moves_load_without_creating_it(ay):
    vehicle = _vehicle()
    static = vehicle.wheel_loads(0.0, 0.0, 0.0)
    loaded = vehicle.wheel_loads(0.0, 0.0, ay)
    assert sum(loaded) == pytest.approx(sum(static), rel=1e-12)


def test_longitudinal_transfer_is_the_pitch_moment_over_the_wheelbase():
    vehicle = _vehicle()
    ax = 0.5 * G
    static = vehicle.wheel_loads(0.0, 0.0, 0.0)
    accelerating = vehicle.wheel_loads(0.0, ax, 0.0)
    front_loss = (static[0] + static[1]) - (accelerating[0] + accelerating[1])
    assert front_loss == pytest.approx(MASS_KG * ax * CG_HEIGHT_M / WHEELBASE_M, rel=1e-9)


def test_combined_accelerations_keep_the_total_and_the_balance():
    vehicle = _vehicle()
    ay, ax = 7.0, 3.0
    fl, fr, rl, rr = vehicle.wheel_loads(0.0, ax, ay)
    assert fl + fr + rl + rr == pytest.approx(MASS_KG * G, rel=1e-12)
    # Lateral transfer is unaffected by longitudinal transfer: the difference across an
    # axle depends only on a_y.
    lltd = _lltd(vehicle)
    assert fr - fl == pytest.approx(2.0 * lltd * MASS_KG * ay * CG_HEIGHT_M / TRACK_FRONT_M, rel=1e-9)


def test_transfer_grows_monotonically_with_lateral_acceleration():
    vehicle = _vehicle()
    differences = [(lambda w: w[1] - w[0])(vehicle.wheel_loads(0.0, 0.0, ay)) for ay in (0.0, 2.0, 4.0, 8.0)]
    assert differences == sorted(differences), f"front axle difference is not monotone in a_y: {differences}"
