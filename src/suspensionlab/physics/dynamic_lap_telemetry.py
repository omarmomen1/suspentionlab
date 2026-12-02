"""
physics/dynamic_lap_telemetry.py
================================
Serialiser-only telemetry for the 14-DOF lap, kept outside the frozen physics file.

The frozen solver (`dynamic_lap_sim.py`) integrates 22 states but only logs a
subset of them. Per-corner wheel hop, wheel speed, tire relaxation and actuator
lag never reach the payload, so a page cannot draw them.

This module adds no physics and changes no frozen byte. It subclasses the frozen
simulator and reads the incoming state on the same decimation the frozen lap loop
logs at. `step()` calls the frozen implementation and returns its result
untouched, so the trajectory is bit-identical to a plain run; the recorded
channels are read from that same trajectory, not from a re-simulation.

Alignment: the frozen loop logs `state` and then calls `step(state, ...)`. The
recorder counts `step()` calls, so sample k of the channels is the same state as
sample k of `result.times`. `channels_payload()` returns arrays that line up with
`result.times` by construction, and the test suite asserts that alignment.

Nothing here may be used to change a number the solver reported. It only carries
state the solver already had.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from suspensionlab.physics.dynamic_lap_sim import (
    DriverControls,
    DynamicLapResult,
    DynamicLapSimulator,
    DynamicTrackModel,
    DynamicVehicleParams,
    DynamicVehicleState,
    solve_dynamic_lap,
)

CORNERS = ("fl", "fr", "rl", "rr")

# The frozen lap loop logs every 10th 1 kHz step, so 100 Hz. Kept in step with it;
# the tests assert the recorded sample count matches result.times, so a change
# there fails loudly instead of misaligning silently.
LOG_DECIMATION = 10

# On-the-wire thinning. The record stays at the loop's own 100 Hz; only the
# serialised copy is thinned, so no number the page shows is interpolated and the
# physics contract is untouched. Every THIN_FACTOR-th sample is kept (20 Hz from
# 100 Hz), and for the channels a page marks peaks on, each kept sample carries
# the exact minimum and maximum of its bucket, so a spike between kept samples is
# still reported exactly. THIN_META travels in the payload and says all of this.
THIN_FACTOR = 5
PEAK_CHANNEL_PREFIXES = ("unsprung_travel_", "unsprung_velocity_")
THIN_META = {
    "source_hz": 1000.0 / LOG_DECIMATION,  # the lap loop logs every LOG_DECIMATION-th 1 kHz step
    "kept_hz": 100.0 / THIN_FACTOR,
    "factor": THIN_FACTOR,
    "alignment": "kept sample k is record sample factor*k; bucket k covers record samples factor*k .. factor*k+factor-1",
    "peaks": "<channel>_min / <channel>_max are the exact per-bucket extrema of the 100 Hz record, never resampled",
}


def bucket_extrema(values: Any, factor: int = THIN_FACTOR) -> tuple:
    """Exact per-bucket (min, max) over consecutive runs of `factor` samples.

    len of each output is ceil(len(values) / factor), and bucket k lines up with
    kept sample k of values[::factor], so a page can mark the true peak on the
    thinned trace without ever seeing the full-rate record.
    """
    seq = list(values)
    mins = [min(seq[i : i + factor]) for i in range(0, len(seq), factor)]
    maxs = [max(seq[i : i + factor]) for i in range(0, len(seq), factor)]
    return mins, maxs


def thin_channel(values: Any, factor: int = THIN_FACTOR) -> tuple:
    """The on-the-wire form of one channel: kept samples plus exact bucket extrema."""
    seq = list(values)
    kept = seq[::factor]
    mins, maxs = bucket_extrema(seq, factor)
    return kept, mins, maxs


@dataclass
class RecordingLapSimulator(DynamicLapSimulator):
    """A frozen simulator that also reads the states it already integrates.

    `record_every` must match the decimation the lap loop logs at.
    """

    record_every: int = LOG_DECIMATION
    samples: Dict[str, List[float]] = field(default_factory=dict)
    calls: int = 0

    def _record(self, state: DynamicVehicleState) -> None:
        s = self.samples
        for corner, key in enumerate(CORNERS):
            s.setdefault(f"unsprung_travel_{key}_mm", []).append(state_z_u(state, corner) * 1000.0)
            s.setdefault(f"unsprung_velocity_{key}_ms", []).append(state_v_u(state, corner))
            s.setdefault(f"wheel_speed_{key}_rads", []).append(state_omega(state, corner))
            s.setdefault(f"tire_relaxation_slip_ratio_{key}", []).append(state.tire_relaxation_sigma_x[corner])
            s.setdefault(f"tire_relaxation_slip_angle_{key}_rad", []).append(state.tire_relaxation_sigma_y[corner])
            s.setdefault(f"actuator_brake_{key}", []).append(state_brake_corner(state, corner))
        s.setdefault("actuator_steering_rad", []).append(state.actuator_steering_rad)
        s.setdefault("actuator_throttle", []).append(state.actuator_throttle)
        s.setdefault("actuator_brake", []).append(state.actuator_brake)

    def step(  # type: ignore[override]
        self,
        current_state: DynamicVehicleState,
        controls: DriverControls,
        track_point: Optional[Any] = None,
        road_curvature: float = 0.0,
        road_bank_rad: float = 0.0,
        road_elevation_m: float = 0.0,
        road_grade_rad: float = 0.0,
    ) -> DynamicVehicleState:
        if self.record_every > 0 and self.calls % self.record_every == 0:
            self._record(current_state)
        self.calls += 1
        return super().step(
            current_state,
            controls,
            track_point=track_point,
            road_curvature=road_curvature,
            road_bank_rad=road_bank_rad,
            road_elevation_m=road_elevation_m,
            road_grade_rad=road_grade_rad,
        )

    def channels_payload(self) -> Dict[str, Any]:
        """The recorded channels, thinned for the wire, shaped like the telemetry dict.

        Every channel is kept at 100 / THIN_FACTOR Hz. Channels under
        PEAK_CHANNEL_PREFIXES also carry exact per-bucket ``_min`` / ``_max``
        arrays, so peak markers read true solver extrema even where the line
        itself is thinned. ``channels_thinning`` documents the transform.
        """
        out: Dict[str, Any] = {}
        for key, values in self.samples.items():
            kept, mins, maxs = thin_channel(values)
            out[key] = kept
            if key.startswith(PEAK_CHANNEL_PREFIXES):
                out[f"{key}_min"] = mins
                out[f"{key}_max"] = maxs
        out["channels_thinning"] = dict(THIN_META)
        return out


def state_z_u(state: DynamicVehicleState, corner: int) -> float:
    return (state.z_u_fl, state.z_u_fr, state.z_u_rl, state.z_u_rr)[corner]


def state_v_u(state: DynamicVehicleState, corner: int) -> float:
    return (state.v_u_fl, state.v_u_fr, state.v_u_rl, state.v_u_rr)[corner]


def state_omega(state: DynamicVehicleState, corner: int) -> float:
    return (state.omega_fl, state.omega_fr, state.omega_rl, state.omega_rr)[corner]


def state_brake_corner(state: DynamicVehicleState, corner: int) -> float:
    return (
        state.actuator_brake_fl,
        state.actuator_brake_fr,
        state.actuator_brake_rl,
        state.actuator_brake_rr,
    )[corner]


def run_dynamic_lap_with_channels(
    simulator: RecordingLapSimulator,
    track_model: DynamicTrackModel,
    **kwargs: Any,
) -> tuple[DynamicLapResult, Dict[str, List[float]]]:
    """Run the frozen lap solver with a recording simulator and return its channels."""
    result = solve_dynamic_lap(simulator, track_model, **kwargs)
    return result, simulator.channels_payload()


def build_recording_simulator(
    params: Optional[DynamicVehicleParams] = None,
    dt_fixed_s: float = 0.001,
) -> RecordingLapSimulator:
    return RecordingLapSimulator(params=params or DynamicVehicleParams(), dt_fixed_s=dt_fixed_s)


def merge_channels_into_payload(payload: Dict[str, Any], channels: Dict[str, List[float]]) -> Dict[str, Any]:
    """Attach the recorded channels to an already-serialised lap payload."""
    telemetry = payload.setdefault("telemetry", {})
    telemetry.update(channels)
    return payload
