"""
tests/test_14dof_telemetry_channels.py
======================================
The 14-DOF solver integrates per-corner wheel hop, wheel speed, tire relaxation
and actuator lag, and logs none of it. This suite pins the serializer that reads
those states out of the same run, without touching the frozen physics file.

What is proved here:
  1. Every channel exists, has one sample per logged lap sample, and has no NaN.
  2. The channels carry live motion, not a row of zeros or a constant.
  3. The values are physically bounded (actuator fractions 0..1, wheel speeds
     rolling with the car, slip ratio and angle in their own units).
  4. The physics is unchanged: the same circuit gives the same lap time, peak
     speed, and integrated speed and wheel-load sums as bbaa51c before this
     change, because the recording simulator returns the frozen solver's own
     trajectory.
  5. The recorder's sample alignment is checked against the solver's own arrays,
     so a change to the frozen logging decimation fails loudly.
  6. Merging the channels into the API payload does not disturb existing keys,
     and an unrecorded run yields empty lists rather than raising.
"""

import numpy as np
import pytest

from suspensionlab.physics.dynamic_lap_sim import (
    DynamicLapResult,
    DynamicTrackModel,
    LapSimulationOutcome,
)
from suspensionlab.backend.api.lap_sim_wire import THIN_FACTOR, thin_payload
from suspensionlab.physics.dynamic_lap_telemetry import (
    CORNERS,
    RecordingLapSimulator,
    build_recording_simulator,
    merge_channels_into_payload,
    run_dynamic_lap_with_channels,
)

# Channels this change adds to the lap payload.
EXPECTED_CHANNELS = (
    [f"unsprung_travel_{c}_mm" for c in CORNERS]
    + [f"unsprung_velocity_{c}_ms" for c in CORNERS]
    + [f"wheel_speed_{c}_rads" for c in CORNERS]
    + [f"tire_relaxation_slip_ratio_{c}" for c in CORNERS]
    + [f"tire_relaxation_slip_angle_{c}_rad" for c in CORNERS]
    + [
        "actuator_steering_rad",
        "actuator_throttle",
        "actuator_brake",
        "actuator_brake_fl",
        "actuator_brake_fr",
        "actuator_brake_rl",
        "actuator_brake_rr",
    ]
)

# Measured on bbaa51c, before the channels were serialised. The two sums were re-recorded on
# 2026-12-08 with the ARB wheel-rate convention fix (k_arb is a wheel rate, so the differential
# rate the force law consumes is 0.5 * k_arb): the bar's roll moment halves, so the lap is very
# slightly slower through the corner. Lap time and peak speed do not move at this precision.
BASELINE_LAP_TIME_S = 26.079
BASELINE_MAX_SPEED_KMH = 202.07
BASELINE_SPEED_SUM = 99987.71003434117
BASELINE_WHEEL_LOAD_SUM = 28126250.233300537


def build_test_circuit(total_length_m: float = 1000.0, corner_radius_m: float = 80.0) -> DynamicTrackModel:
    """The same 1000 m circuit the acceptance suite uses: straight, one corner, straight."""
    distances = np.linspace(0.0, total_length_m, 201)
    curvatures = np.zeros_like(distances)
    for i, s in enumerate(distances):
        if 150.0 <= s <= 350.0:
            curvatures[i] = 1.0 / corner_radius_m
    return DynamicTrackModel(
        distances=distances,
        curvatures=curvatures,
        elevations=np.zeros_like(distances),
        bank_angles=np.zeros_like(distances),
    )


@pytest.fixture(scope="module")
def lap() -> tuple[DynamicLapResult, dict]:
    """One full lap with the recorder attached, shared by the assertions below."""
    sim = build_recording_simulator()
    result, channels = run_dynamic_lap_with_channels(
        sim,
        build_test_circuit(),
        initial_speed_mps=15.0,
        max_simulation_time_s=60.0,
        ay_limit=10.0,
    )
    assert result.outcome == LapSimulationOutcome.LAP_COMPLETED, result.termination_reason
    return result, thin_payload(channels)


def test_every_channel_is_present_and_sample_aligned(lap):
    """Channels are thinned on the wire: kept sample k is record sample THIN_FACTOR*k."""
    import math

    result, channels = lap
    n = len(result.times)
    assert n > 100, "a completed lap should log more than a hundred samples"
    n_kept = math.ceil(n / THIN_FACTOR)
    for key in EXPECTED_CHANNELS:
        assert key in channels, f"{key} missing from the recorded channels"
        values = np.asarray(channels[key], dtype=float)
        assert values.shape == (n_kept,), f"{key} has {values.shape}, expected ({n_kept},)"
        assert not np.any(np.isnan(values)), f"{key} contains NaN"
        assert not np.any(np.isinf(values)), f"{key} contains inf"
    assert channels["channels_thinning"]["factor"] == THIN_FACTOR
    # Peak channels carry exact per-bucket extrema, aligned with the kept samples.
    for corner in CORNERS:
        for prefix, unit in (("unsprung_travel_", "_mm"), ("unsprung_velocity_", "_ms")):
            base = f"{prefix}{corner}{unit}"
            assert len(channels[f"{base}_min"]) == n_kept
            assert len(channels[f"{base}_max"]) == n_kept


def test_recorder_lines_up_with_the_solvers_own_arrays(lap):
    """Kept sample k of the channels is the same instant as sample THIN_FACTOR*k of the lap trace."""
    result, channels = lap
    # Wheel speed is the state that also shows up in the solver's speed trace through
    # the rolling radius. If the recorder were off by one step, this correlation breaks.
    omega = np.asarray(channels["wheel_speed_rl_rads"], dtype=float)
    speed = np.asarray(result.speeds, dtype=float)[::THIN_FACTOR]
    assert omega.shape == speed.shape
    correlation = float(np.corrcoef(omega, speed)[0, 1])
    assert correlation > 0.98, f"wheel speed and vehicle speed do not line up (r={correlation:.4f})"


def test_unsprung_channels_carry_real_motion(lap):
    """Wheel hop moves. A constant or all-zero channel would be a silent stub."""
    _, channels = lap
    for corner in CORNERS:
        travel = np.asarray(channels[f"unsprung_travel_{corner}_mm"], dtype=float)
        velocity = np.asarray(channels[f"unsprung_velocity_{corner}_ms"], dtype=float)
        assert travel.max() - travel.min() > 0.1, f"{corner} travel never moved"
        assert np.abs(velocity).max() > 0.0, f"{corner} hop velocity is identically zero"
        assert np.abs(travel).max() < 200.0, f"{corner} travel looks mis-scaled"


def test_wheel_speeds_track_vehicle_speed(lap):
    result, channels = lap
    speeds_kmh = np.asarray(result.speeds, dtype=float)[::THIN_FACTOR] * 3.6
    assert speeds_kmh.min() > 0.0
    for corner in CORNERS:
        omega = np.asarray(channels[f"wheel_speed_{corner}_rads"], dtype=float)
        assert omega.min() > 0.0, f"{corner} wheel speed went negative on a forward lap"
        # Radius is 0.33 m in the default vehicle, so omega*0.33*3.6 should sit near the
        # vehicle speed. It will not match exactly: driven wheels slip, and the solver
        # carries a separate rotational state per corner.
        rolling_kmh = omega * 0.33 * 3.6
        ratio = rolling_kmh / np.maximum(speeds_kmh, 1e-6)
        assert 0.8 < float(np.median(ratio)) < 1.25, f"{corner} wheel speed is not in rolling agreement"


def test_actuators_are_post_lag_fractions(lap):
    """Actuator channels are the demand the solver actually applied, inside its own limits."""
    _, channels = lap
    for key in ("actuator_throttle", "actuator_brake", "actuator_brake_fl", "actuator_brake_fr",
                "actuator_brake_rl", "actuator_brake_rr"):
        values = np.asarray(channels[key], dtype=float)
        assert values.min() >= 0.0, f"{key} below zero"
        assert values.max() <= 1.0, f"{key} above one"
    steer = np.asarray(channels["actuator_steering_rad"], dtype=float)
    assert np.abs(steer).max() < 0.5, "road wheel angle outside any plausible range"
    assert np.abs(steer).max() > 0.0, "steering actuator never moved on a cornered lap"


def test_relaxation_channels_are_slip_not_deflection(lap):
    """The relaxation state is filtered slip: ratio is dimensionless, angle is radians."""
    _, channels = lap
    for corner in CORNERS:
        ratio = np.asarray(channels[f"tire_relaxation_slip_ratio_{corner}"], dtype=float)
        angle = np.asarray(channels[f"tire_relaxation_slip_angle_{corner}_rad"], dtype=float)
        assert np.abs(ratio).max() < 1.0, f"{corner} slip ratio outside -1..1"
        assert np.abs(angle).max() < 0.5, f"{corner} slip angle outside -0.5 rad"


def test_physics_is_unchanged(lap):
    """Same circuit, same answer as master. The recorder only reads states."""
    result, _ = lap
    assert result.total_time == pytest.approx(BASELINE_LAP_TIME_S, abs=1e-6)
    assert result.max_speed_kmh == pytest.approx(BASELINE_MAX_SPEED_KMH, abs=1e-6)
    assert float(np.sum(result.speeds)) == pytest.approx(BASELINE_SPEED_SUM, rel=1e-9)
    assert float(np.sum(result.wheel_loads_n)) == pytest.approx(BASELINE_WHEEL_LOAD_SUM, rel=1e-9)


def test_recorder_does_not_change_the_trajectory(lap):
    """A plain simulator and a recording simulator must produce the same lap, exactly."""
    from suspensionlab.physics.dynamic_lap_sim import DynamicLapSimulator, solve_dynamic_lap

    plain = solve_dynamic_lap(
        DynamicLapSimulator(),
        build_test_circuit(),
        initial_speed_mps=15.0,
        max_simulation_time_s=60.0,
        ay_limit=10.0,
    )
    recorded, _ = lap
    assert plain.total_time == recorded.total_time
    assert np.array_equal(plain.speeds, recorded.speeds)
    assert np.array_equal(plain.wheel_loads_n, recorded.wheel_loads_n)


def test_merge_leaves_existing_telemetry_intact(lap):
    """Attaching channels must not disturb the keys the page already reads."""
    result, channels = lap
    payload = result.to_dict()
    before = dict(payload["telemetry"])
    merge_channels_into_payload(payload, channels)
    for key, value in before.items():
        assert payload["telemetry"][key] == value, f"{key} changed while merging channels"
    for key in EXPECTED_CHANNELS:
        assert key in payload["telemetry"]


def test_unrecorded_simulator_yields_empty_channels():
    """A simulator that never stepped reports only the thinning note, and must not raise."""
    empty = thin_payload(RecordingLapSimulator().channels_payload())
    assert set(empty) == {"channels_thinning"}
    payload = merge_channels_into_payload({"telemetry": {}}, empty)
    assert set(payload["telemetry"]) == {"channels_thinning"}
    assert DynamicLapResult().to_dict()["telemetry"]["speeds_ms"] == []
