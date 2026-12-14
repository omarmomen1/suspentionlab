"""The cornering limit must be set by balance, not by the sum of both axles' grip.

A steady-state corner balances yaw, so the lateral demand splits between the axles in
proportion to their static wheel loads: the front axle carries ``m a_y wdf`` and the rear
``m a_y (1 - wdf)``. The cornering limit is therefore where the first of those two demands
meets its own axle's capacity. Adding both axles' peak capacity and setting the total
against ``m a_y`` asks the car to produce a yaw moment nothing balances, and it makes roll
stiffness distribution almost inert: the sum of the vertical loads is fixed by mass, aero
and vertical acceleration, so the total capacity moves only through tyre load sensitivity.

Measured on master 7a99eb4c with the GT3 preset on ref-spa-francorchamps, at the peak
lateral node: the front axle is asked for 105.8% of its capacity while the two axles'
capacities sum to exactly ``m a_y``. A 20% shift in load transfer distribution moves that
lap by 0.024 s, and a 10.5-point brake balance change moves it by nothing at all.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

CASES = (("preset-gt3-1300kg", "ref-spa-francorchamps"), ("preset-fsae-300kg", "ref-elevation-circuit"))


def _engine(vehicle_id: str, track_id: str, **quantities):
    manifest = vehicle_presets()[vehicle_id]
    if quantities:
        values = dict(manifest.quantities)
        for name, value in quantities.items():
            values[name] = values[name].model_copy(update={"value": float(value)})
        manifest = manifest.model_copy(update={"quantities": values})
    tires = reference_tires()
    engine = ApexLapEngine(
        reference_tracks()[track_id],
        tires[manifest.tire_front_id],
        tires[manifest.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )
    return manifest, engine


def _at_peak(vehicle_id: str, track_id: str):
    manifest, engine = _engine(vehicle_id, track_id)
    result = engine.solve(manifest)
    constants = engine._constants(manifest)
    node = int(np.argmax(np.abs(result.lat_g)))
    speed = float(result.speed_profile[node])
    camber = np.radians(result.camber_deg[:, node])
    return engine, constants, result, node, speed, camber


@pytest.mark.parametrize("vehicle_id,track_id", CASES)
def test_the_limit_is_where_the_first_axle_saturates(vehicle_id, track_id):
    """At the returned limit, one axle's own share of the demand is exactly used up."""
    engine, constants, result, node, speed, camber = _at_peak(vehicle_id, track_id)
    lltd = float(result.lltd_used)
    limit = engine._lateral_limit(constants, node, speed, lltd, camber)

    loads = engine._corner_loads(constants, node, speed, limit, 0.0, lltd)
    front, rear = engine._capacity(constants, loads, camber)
    mass, wdf = constants["mass"], constants["wdf"]
    front_share = front / (mass * wdf)
    rear_share = rear / (mass * (1.0 - wdf))

    # The limit is the more heavily committed axle's own capacity, not the sum of both.
    assert min(front_share, rear_share) == pytest.approx(limit, rel=1e-6)
    # And the other axle still has something left, which is what balance means.
    assert max(front_share, rear_share) > limit * 1.001


@pytest.mark.parametrize("vehicle_id,track_id", CASES)
def test_roll_stiffness_distribution_moves_the_limit(vehicle_id, track_id):
    """Moving load transfer to the front must lower the cornering limit, as understeer does."""
    engine, constants, result, node, speed, camber = _at_peak(vehicle_id, track_id)

    front_stiff = engine._lateral_limit(constants, node, speed, 0.65, camber)
    rear_stiff = engine._lateral_limit(constants, node, speed, 0.40, camber)

    assert front_stiff < rear_stiff
    # Tyre load sensitivity alone moves the sum of both axles by a few tenths of a per
    # cent; a 25-point shift in distribution that only did that would leave a setup
    # engineer's ARB choice invisible on the page.
    assert front_stiff < rear_stiff * 0.99

# Removed: test_a_stiffer_front_arb_costs_lap_time_and_a_stiffer_rear_gains_it.
#
# It asserted that a stiffer front anti-roll bar always costs lap time and a stiffer rear always
# gains it, on every preset and circuit. That is false as a universal: it is true where the lap is
# limited by front longitudinal capacity, and it inverts where the car is limited by the rear axle's,
# which is what a rear-drive car does out of a slow corner. Measured on the joint frontier, GT3:
# Spa and Monza gain 0.2306 s and 0.0769 s from a stiffer front bar and are rear-limited, Silverstone
# loses 0.0743 s and is front-limited.
#
# The replacement lives in tests/apexsim/test_joint_frontier_binds_the_right_axis.py, and it asks
# which axle the lap is short of grip on - by raising each tyre's friction scale by one per cent in
# turn - rather than naming circuits. This note is here so the next reader does not restore the
# universal that was wrong.
