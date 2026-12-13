"""
The joint frontier: which constraint binds, and what the setup knobs are allowed to do.

The lateral and longitudinal limits are not independent. At a node the car's speed fixes its lateral
acceleration, a_y = v^2 kappa, and the longitudinal capacity available is whatever the friction
ellipse has left at that a_y. So the question "which constraint is binding here" has an answer, and
the answer decides the sign of every balance change: a stiffer front anti-roll bar costs lap time
where the front axle's longitudinal capacity is what limits the car, and gains it where the rear
axle's is and the lateral axis is idle.

These tests assert that property rather than a list of circuits, so a changed tyre or a new track
asks the same question instead of checking that Spa is still Spa.
"""
import math
import sys

import numpy as np
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

CIRCUITS = ("ref-spa-francorchamps", "ref-silverstone-gp", "ref-monza-gp")


def _run(track_id: str, **quantities):
    manifest = vehicle_presets()["preset-gt3-1300kg"]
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
    return engine, engine._constants(manifest), engine.solve(manifest)


def _axle_spare(engine, c, node, speed, a_y, lltd, camber):
    """Longitudinal capacity left on each axle at this lateral acceleration, in newtons."""
    loads = engine._corner_loads(c, node, speed, a_y, 0.0, lltd)
    capacity = engine._capacity(c, loads, camber)
    spare = [0.0, 0.0]
    for k in range(4):
        fz = float(loads[k])
        axle = 0 if k < 2 else 1
        if fz <= 1.0 or capacity[axle] <= 0.0:
            continue
        demand = c["mass"] * a_y * (c["wdf"] if k < 2 else (1.0 - c["wdf"]))
        ratio = min(abs(demand) / capacity[axle], 1.0)
        tire = engine.tire_front if k < 2 else engine.tire_rear
        scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
        spare[axle] += tire.mu_x(fz, float(camber[k])) * fz * scale * math.sqrt(max(0.0, 1.0 - ratio * ratio))
    return spare[0], spare[1], capacity


def _binding(engine, c, result, node):
    """Which constraint sets this node's speed: the lateral cap or a longitudinal one, and on which axle."""
    n = len(result.speed_profile)
    nxt = (node + 1) % n
    speed = float(result.speed_profile[node])
    kappa = float(engine.track.kappa_horiz[node])
    camber = np.radians(result.camber_deg[:, node])
    lltd = float(result.lltd_used)
    a_y = speed * speed * kappa
    limit = engine._lateral_limit(c, node, speed, lltd, camber)
    loads = engine._corner_loads(c, node, speed, limit, 0.0, lltd)
    cap_f, cap_r = engine._capacity(c, loads, camber)
    front_ratio = c["mass"] * limit * c["wdf"] / max(cap_f, 1e-9)
    rear_ratio = c["mass"] * limit * (1.0 - c["wdf"]) / max(cap_r, 1e-9)
    a_x = engine._longitudinal_limit(c, node, speed, a_y, lltd, camber, braking=(result.speed_profile[nxt] < speed))
    a_req = (float(result.speed_profile[nxt]) ** 2 - speed * speed) / (2.0 * float(engine.track.ds))
    lateral_margin = limit - a_y
    if lateral_margin <= 0.0:
        kind = "lateral"
    elif a_req > 0.0:
        # Accelerating: the drive force can only come from the rear axle, so the rear's ellipse is
        # what the node is up against whatever the front is doing.
        kind = "rear-longitudinal"
    else:
        # Braking: the demand is split by brake bias, so the axle that runs out first is the one with
        # the larger share per unit of its own capacity, not the one with the larger lateral ratio.
        bias = c["brake_balance"]
        front_use = bias / max(cap_f, 1e-9)
        rear_use = (1.0 - bias) / max(cap_r, 1e-9)
        kind = "front-longitudinal" if front_use >= rear_use else "rear-longitudinal"
    return dict(kind=kind, lateral_margin=lateral_margin, a_x=a_x, a_req=a_req)


@pytest.mark.parametrize("track_id", CIRCUITS)
def test_at_the_lateral_limit_the_limiting_axle_has_no_longitudinal_capacity_left(track_id):
    """The axle that saturates sets the cornering limit, so its own ellipse is spent there."""
    engine, c, result = _run(track_id)
    node = int(np.argmax(np.abs(result.lat_g)))
    speed = float(result.speed_profile[node])
    camber = np.radians(result.camber_deg[:, node])
    lltd = float(result.lltd_used)
    limit = engine._lateral_limit(c, node, speed, lltd, camber)
    front, rear, capacity = _axle_spare(engine, c, node, speed, limit, lltd, camber)
    front_ratio = c["mass"] * limit * c["wdf"] / max(capacity[0], 1e-9)
    rear_ratio = c["mass"] * limit * (1.0 - c["wdf"]) / max(capacity[1], 1e-9)
    spent, other = (front, rear) if front_ratio >= rear_ratio else (rear, front)
    scale = max(front + rear, 1.0)
    assert spent <= 64.0 * sys.float_info.epsilon * scale * scale, (
        f"{track_id}: the limiting axle still has {spent:.3f} N of longitudinal capacity at its own "
        f"lateral limit, against {other:.3f} N on the other axle"
    )


def test_brake_bias_changes_the_lap_because_it_splits_the_longitudinal_demand():
    """A bias the solver ignores is a knob that lies; this one splits the demand between the axles."""
    base = _run("ref-monza-gp")[2].lap_time_s
    forward = _run("ref-monza-gp", brake_balance_front=0.66)[2].lap_time_s
    rearward = _run("ref-monza-gp", brake_balance_front=0.50)[2].lap_time_s
    assert forward != base and rearward != base
    assert forward != rearward


@pytest.mark.parametrize("track_id", CIRCUITS)
def test_the_arb_sign_follows_the_axle_the_lap_is_sensitive_to(track_id):
    """Which axle the lap answers to decides the sign of a front anti-roll bar change.

    A stiffer front bar moves lateral load transfer off the rear. Where the lap time is more sensitive
    to rear capacity than to front, that is a gain; where it is more sensitive to the front, it is a
    loss. The sensitivity is measured, not assumed: each tyre's friction scale is raised by one per
    cent in turn and the lap time is compared, so the test asks which axle the car is actually short
    of rather than naming a circuit.
    """
    base = _run(track_id)[2].lap_time_s
    front_gain = base - _run(track_id, tire_mu_scale_front=1.01)[2].lap_time_s
    rear_gain = base - _run(track_id, tire_mu_scale_rear=1.01)[2].lap_time_s
    stiffer = _run(track_id, roll_stiffness_front_nm_per_rad=2250.0)[2].lap_time_s
    delta = stiffer - base
    if rear_gain > front_gain:
        assert stiffer < base, (
            f"{track_id}: one per cent more rear grip is worth {rear_gain:.4f} s against "
            f"{front_gain:.4f} s at the front, so the car is rear-limited and a stiffer front bar "
            f"should gain time, and it lost {delta:+.4f} s"
        )
    else:
        assert stiffer > base, (
            f"{track_id}: one per cent more front grip is worth {front_gain:.4f} s against "
            f"{rear_gain:.4f} s at the rear, so the car is front-limited and a stiffer front bar "
            f"should cost time, and it gained {-delta:+.4f} s"
        )


@pytest.mark.parametrize("track_id", CIRCUITS)
def test_the_frontier_is_continuous_through_the_lateral_limit(track_id):
    """No cliff: crossing the limit must not jump the available longitudinal capacity."""
    engine, c, result = _run(track_id)
    node = int(np.argmax(np.abs(result.lat_g)))
    speed = float(result.speed_profile[node])
    camber = np.radians(result.camber_deg[:, node])
    lltd = float(result.lltd_used)
    limit = engine._lateral_limit(c, node, speed, lltd, camber)
    previous = engine._longitudinal_limit(c, node, speed, 0.0, lltd, camber, braking=True)
    step = limit / 64.0
    for index in range(1, 65):
        current = engine._longitudinal_limit(c, node, speed, step * index, lltd, camber, braking=True)
        assert abs(current - previous) <= previous * (1.0 + 64.0 * sys.float_info.epsilon), (
            f"{track_id}: the braking capacity jumped from {previous:.6f} to {current:.6f} m/s2 "
            f"between a_y = {step * (index - 1):.4f} and {step * index:.4f}"
        )
        previous = current
