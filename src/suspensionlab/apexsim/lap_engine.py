"""ApexSim 2.0 coupled quasi-steady lap solver.

The solver consumes a :class:`VehicleTruthManifest`, a front and rear
:class:`TireModel`, a :class:`Track3D` and a :class:`RackSweepKinematics`, and
produces a converged speed profile with per-corner vertical loads.

Model
-----
Quasi-steady in the longitudinal/lateral plane, coupled to the track's vertical
curvature and to the suspension's kinematics:

* vertical load at a node: ``N = m (g cos(theta) cos(phi) + v^2 kappa_vert)``
  plus aero downforce, split by static weight distribution, longitudinal
  transfer ``m a_x h / L`` and lateral transfer ``m a_y h * LLTD / t``.
* corner grip capacity: ``mu_y(Fz, camber) * Fz`` (the Magic Formula peak is
  ``D = mu_y Fz``), scaled by the manifest's per-axle friction scale.
* lateral limit: bisection on ``a_y`` so that the first axle to saturate does so
  exactly. Steady-state yaw balance splits the lateral demand between the axles in
  proportion to their static wheel loads (front ``m a_y wdf``, rear
  ``m a_y (1 - wdf)``), and the load transfer the acceleration itself causes is in
  the corner loads. Roll stiffness distribution reaches the result through that
  load transfer, which is what makes an ARB choice visible in the lap.
* braking and traction limits from the friction ellipse remaining after the
  lateral demand, capped by the manifest's brake force, drive force and power.
  Traction is limited by the axle or axles the manifest says the engine drives
  (``drive``): the rear axle for a rear-drive car and for every manifest that
  states no drive layout, the front axle for a front-drive car, and both axles
  for an all-wheel-drive car, either on a stated torque split or, when none is
  stated, apportioned freely (an upper bound, and the run says so). Drive layout
  changes this limit only: the cornering limit below is evaluated with no drive
  force on the tyres, so steady-state lateral grip does not depend on it.
* camber and motion ratio come from the rack kinematics at the current wheel
  travel, via a precomputed travel table.
* bumpstop engagement adds roll stiffness to that axle, which moves the lateral
  load-transfer distribution (LLTD) and therefore the balance.
* reported axle utilisation: per axle, the lateral demand split ``m a_y wdf``
  against that axle's own peak lateral capacity, at the corner loads the
  cornering limit itself evaluates. The number the report shows and the number
  the limit bisects on are therefore the same number, and the axle that ran out
  of grip reads 100.0 on both.

The speed profile is solved with cyclic backward (braking) and forward
(traction) passes over the closed loop, iterated until the profile stops
changing. ``solver_converged`` is true only when the seam speed stops moving
between passes (``seam_speed_change_ms``) and no node moves by more than the
tolerance (``pass_change``) within the pass cap.

The start and the end of the lap are one segment apart, so on a circuit whose
start/finish line sits inside an acceleration or braking zone ``v(0)`` and
``v(end)`` are not equal and must not be: ``seam_gap_ms`` and ``seam_gap_pct``
report that difference as a diagnostic. Closure is decided by
``seam_excess_ms2``, how far the start/finish segment exceeds the car's
longitudinal limit: a lap is closed when that segment obeys the same limit as
every other segment of the loop (0.0 excess) and the pass loop converged. The
percentage does not decide the verdict, because it depends on where the
start/finish line sits rather than on the solve: moving the line to another node
reproduces the rotated speed profile and the same lap time, while the percentage
moves with the line.

Limitations, stated rather than hidden
--------------------------------------
Transient damper behaviour, tire relaxation length, differential behaviour,
driver model and aero map dependence on ride height and yaw are not modelled.
The car is a rigid body on four independent quasi-steady contact patches.
Power-on balance is not modelled: the cornering limit carries no drive force, so
the engine does not predict understeer or oversteer caused by being on the
throttle. The limit is solved at Fx = 0, which also means the small tractive force
a driven axle supplies against drag and rolling resistance at constant speed is not
subtracted from its lateral capacity; the friction ellipse costs a sliver of grip
there, negligible at skidpad speed and growing with speed. Combined load enters one way only, through the traction limit falling
as the lateral demand on the driven axle rises. The driven axle's normal load is
read where it is computed, with no longitudinal load transfer under drive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from suspensionlab.apexsim.aero_map import AeroMapEvaluator, AeroMapRangeError
from suspensionlab.apexsim.rack_kinematics import RackSweepKinematics
from suspensionlab.apexsim.tire_model import TireModel
from suspensionlab.shared.lateral_transfer import limit_lateral_transfer
from suspensionlab.apexsim.track_3d import AIR_DENSITY, GRAVITY, Track3D
from suspensionlab.apexsim.truth_registry import (
    LAP_ENGINE_REQUIRED,
    VehicleTruthManifest,
)

CORNERS: Tuple[str, str, str, str] = ("FL", "FR", "RL", "RR")


class LapEngineError(ValueError):
    """The solver was given something it cannot simulate."""


@dataclass(frozen=True)
class LapConfig:
    """Solver controls. Nothing here changes the physics, only the iteration."""

    rho: float = AIR_DENSITY
    max_passes: int = 24
    # Tolerance on the per-pass change of the seam speed and of any node, in m/s.
    # It is a convergence test on the iteration, not a limit on |v(0) - v(end)|.
    closure_tolerance_ms: float = 0.01
    sectors: int = 4
    max_lateral_g: float = 6.0
    gravity: float = GRAVITY
    bisection_iterations: int = 26
    travel_table_points: int = 41


# A reporting band, not a gate. This used to decide whether a lap counted as closed, and that was
# wrong: it is a fraction of v(0), and v(0) sits at one end of a single 20-30 m segment, so on a
# circuit whose start/finish line falls inside a braking or acceleration zone the fraction is large
# on a solve that is perfectly fine. The engine's own tracks showed it - Spa with GT3 read 18.6 %,
# later 23.5 %, on a profile whose lap time is unchanged when the start/finish line is moved. The
# measured basis below is kept so the number is not mistaken for a solver tolerance; closure is
# decided by seam_excess_ms2, the physical test, and the percentage is reported as a diagnostic.
#
# Measured on the presets that ship with the engine: 0.000 % (Silverstone with both presets, the
# FSAE endurance track with the FSAE preset), 1.095 % (the elevation circuit with GT3), 6.465 % (the
# FSAE endurance track with GT3), 13.461 % (Spa with FSAE), 18.634 % (Spa with GT3 before the road
# profile correction, 23.507 % after it).
SEAM_CLOSURE_LIMIT_PCT = 2.0

#: How far the start/finish segment may exceed the longitudinal limit the rest of the lap obeys
#: before the lap is not reported as closed, in m/s2. A stated tolerance rather than an equality
#: test against 0.0: the segment's demand is a difference of squares over a distance, so an exactly
#: consistent seam can land a few ulp either side of zero (Spa with the FSAE preset reads 8.9e-16).
SEAM_EXCESS_TOLERANCE_MS2 = 1e-6

#: What the reported per-axle utilisation is measured against. It is the same basis the cornering
#: limit bisects on, so the reported saturation and the limit cannot disagree about which axle is
#: the one that ran out. Evaluating it instead at the solved corner loads, which include the
#: longitudinal transfer, asks a different question: at an acceleration node the front axle then
#: reads far above 100% of a capacity it was never compared against.
AXLE_UTILIZATION_BASIS = (
    "lateral demand split m*a_y*wdf against each axle's own peak lateral capacity, at the corner "
    "loads the cornering limit evaluates: no longitudinal load transfer. A lateral-limited node "
    "reads 100.0 on the axle that saturated, and this is the figure the cornering regime label "
    "follows."
)

#: The same ratio evaluated at the solved corner loads, which do include the longitudinal transfer.
#: It answers a different question, which axle is carrying more of its capacity under the loads the
#: car is actually under at that node, and it is reported beside the limit-basis figure rather than
#: instead of it. It can exceed 100% where the car is also accelerating or braking hard, because the
#: cornering limit does not model combined load; that is a property of the model, not of this number.
AXLE_UTILIZATION_COMBINED_BASIS = (
    "the same demand split against each axle's peak lateral capacity, at the solved corner loads "
    "including longitudinal load transfer. Not the basis the cornering limit uses, so it can "
    "exceed 100% at a node where the car is also accelerating or braking."
)


@dataclass
class LapResult:
    """Everything one run produced, including what it could not verify."""

    lap_time_s: Optional[float]
    speed_profile: np.ndarray
    corner_loads: np.ndarray  # (4, n) N
    lat_g: np.ndarray
    long_g: np.ndarray
    ride_heights: np.ndarray  # (4, n) m
    bumpstop_margin: np.ndarray  # (4, n) m
    sector_times_s: List[float]
    sector_edges_s: List[float]
    solver_converged: bool
    seam_speed_change_ms: float  # how far v(0) moved across the last pass
    seam_gap_ms: float  # |v(0) - v(end)|, the speed change across the start/finish segment
    seam_gap_pct: float  # that gap as a percentage of v(0)
    seam_excess_ms2: float  # how far the seam segment exceeds the longitudinal limit
    seam_closed: bool  # whether |v(0) - v(end)| is inside SEAM_CLOSURE_LIMIT_PCT
    lap_completed: bool
    solver_warnings: List[str]
    passes_used: int
    run_hash: str
    confidence_tier: str
    epistemic_warnings: List[str]
    understeer_gradient_deg_per_g: float
    aero_balance_front: float
    peak_lat_g: float
    peak_long_g: float
    min_ground_clearance_m: float
    min_bumpstop_margin_m: float
    lltd_used: float
    track_length_m: float
    wheel_travel: np.ndarray = field(default_factory=lambda: np.zeros((4, 0), dtype=float))
    camber_deg: np.ndarray = field(default_factory=lambda: np.zeros((4, 0), dtype=float))
    slip_utilization_pct: np.ndarray = field(default_factory=lambda: np.zeros((4, 0), dtype=float))
    #: Per-axle lateral utilisation (%), rows front then rear, on the basis stated in
    #: ``AXLE_UTILIZATION_BASIS``: the same one the cornering limit bisects on.
    axle_utilization_pct: np.ndarray = field(default_factory=lambda: np.zeros((2, 0), dtype=float))
    #: The same ratio at the solved corner loads, on ``AXLE_UTILIZATION_COMBINED_BASIS``. Reported
    #: so the combined-load picture is still visible, and named so it cannot be mistaken for the
    #: figure the limit uses.
    axle_utilization_combined_pct: np.ndarray = field(
        default_factory=lambda: np.zeros((2, 0), dtype=float)
    )
    bottleneck_regime: List[str] = field(default_factory=list)
    track_s_m: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=float))
    #: Which installation ratio (spring travel / wheel travel) each axle used, and
    #: where it came from: "manifest" when the car states one, "rack_sweep" when it
    #: does not and the engine falls back to the rack geometry as it always has.
    installation_ratio: dict = field(default_factory=dict)

    def to_contract_dict(self, max_nodes: int = 400) -> dict:
        stride = max(1, int(math.ceil(self.speed_profile.size / max_nodes)))
        idx = np.arange(0, self.speed_profile.size, stride)
        n = self.speed_profile.size
        has_travel = self.wheel_travel.shape == (4, n)
        has_camber = self.camber_deg.shape == (4, n)
        has_util = self.slip_utilization_pct.shape == (4, n)
        has_axle_util = self.axle_utilization_pct.shape == (2, n)
        has_axle_util_combined = self.axle_utilization_combined_pct.shape == (2, n)
        has_s = self.track_s_m.size == n
        regimes = (
            [self.bottleneck_regime[int(i)] for i in idx]
            if len(self.bottleneck_regime) == n
            else ["POWER" for _ in idx]
        )
        return {
            "lap_time_s": self.lap_time_s,
            "solver_converged": self.solver_converged,
            "seam_speed_change_ms": self.seam_speed_change_ms,
            "seam_gap_ms": self.seam_gap_ms,
            "seam_gap_pct": self.seam_gap_pct,
            "seam_closed": self.seam_closed,
            "seam_excess_ms2": self.seam_excess_ms2,
            "lap_completed": self.lap_completed,
            "solver_warnings": list(self.solver_warnings),
            "passes_used": self.passes_used,
            "run_hash": self.run_hash,
            "confidence_tier": self.confidence_tier,
            "epistemic_warnings": list(self.epistemic_warnings),
            "sector_times_s": list(self.sector_times_s),
            "sector_edges_s": list(self.sector_edges_s),
            "track_length_m": self.track_length_m,
            "understeer_gradient_deg_per_g": self.understeer_gradient_deg_per_g,
            "aero_balance_front": self.aero_balance_front,
            "peak_lat_g": self.peak_lat_g,
            "peak_long_g": self.peak_long_g,
            "min_ground_clearance_m": self.min_ground_clearance_m,
            "min_bumpstop_margin_m": self.min_bumpstop_margin_m,
            "lltd_used": self.lltd_used,
            "installation_ratio": dict(self.installation_ratio),
            "nodes": {
                "index": idx.tolist(),
                "s_m": self.track_s_m[idx].tolist() if has_s else idx.tolist(),
                "speed_ms": self.speed_profile[idx].tolist(),
                "lat_g": self.lat_g[idx].tolist(),
                "long_g": self.long_g[idx].tolist(),
                "bottleneck_regime": regimes,
                "corner_loads_n": {
                    corner: self.corner_loads[k][idx].tolist()
                    for k, corner in enumerate(CORNERS)
                },
                "ride_heights_m": {
                    corner: self.ride_heights[k][idx].tolist()
                    for k, corner in enumerate(CORNERS)
                },
                "bumpstop_margin_m": {
                    corner: self.bumpstop_margin[k][idx].tolist()
                    for k, corner in enumerate(CORNERS)
                },
                "wheel_travel_m": {
                    corner: (self.wheel_travel[k][idx].tolist() if has_travel else [0.0] * idx.size)
                    for k, corner in enumerate(CORNERS)
                },
                "camber_deg": {
                    corner: (self.camber_deg[k][idx].tolist() if has_camber else [0.0] * idx.size)
                    for k, corner in enumerate(CORNERS)
                },
                "slip_utilization_pct": {
                    corner: (self.slip_utilization_pct[k][idx].tolist() if has_util else [0.0] * idx.size)
                    for k, corner in enumerate(CORNERS)
                },
                "axle_utilization_pct": {
                    "basis": AXLE_UTILIZATION_BASIS,
                    "front": (
                        self.axle_utilization_pct[0][idx].tolist()
                        if has_axle_util
                        else [0.0] * idx.size
                    ),
                    "rear": (
                        self.axle_utilization_pct[1][idx].tolist()
                        if has_axle_util
                        else [0.0] * idx.size
                    ),
                },
                "axle_utilization_combined_pct": {
                    "basis": AXLE_UTILIZATION_COMBINED_BASIS,
                    "front": (
                        self.axle_utilization_combined_pct[0][idx].tolist()
                        if has_axle_util_combined
                        else [0.0] * idx.size
                    ),
                    "rear": (
                        self.axle_utilization_combined_pct[1][idx].tolist()
                        if has_axle_util_combined
                        else [0.0] * idx.size
                    ),
                },
            },
        }


class _TravelTable:
    """Camber and motion ratio as functions of wheel travel, from the rack sweep."""

    def __init__(self, rack: RackSweepKinematics, travel_min: float, travel_max: float, points: int) -> None:
        if travel_max <= travel_min:
            raise LapEngineError("travel table needs travel_max > travel_min")
        self.travels = np.linspace(travel_min, travel_max, points)
        self.camber: Dict[str, np.ndarray] = {}
        self.motion_ratio: Dict[str, np.ndarray] = {}
        for side, corners in (("right", ("FR", "RR")), ("left", ("FL", "RL"))):
            camber_values = []
            mr_values = []
            for travel in self.travels:
                pose = rack.pose(float(travel), 0.0, side)
                camber_values.append(pose.camber_rad)
                mr_values.append(pose.motion_ratio)
            for corner in corners:
                self.camber[corner] = np.array(camber_values)
                self.motion_ratio[corner] = np.array(mr_values)

    def camber_at(self, corner: str, travel_m: float) -> float:
        return float(np.interp(travel_m, self.travels, self.camber[corner]))

    def motion_ratio_at(self, corner: str, travel_m: float) -> float:
        return float(np.interp(travel_m, self.travels, self.motion_ratio[corner]))


class ApexLapEngine:
    """The coupled lap solver."""

    def __init__(
        self,
        track: Track3D,
        tire_front: TireModel,
        tire_rear: TireModel,
        rack: RackSweepKinematics,
        config: Optional[LapConfig] = None,
    ) -> None:
        self.track = track
        self.tire_front = tire_front
        self.tire_rear = tire_rear
        self.rack = rack
        self.config = config or LapConfig()
        # set when any node's lateral acceleration was clamped at the rollover limit
        self._rollover_capped = False
        if self.config.max_passes < 1:
            raise LapEngineError("max_passes must be at least 1")
        if self.config.sectors < 1:
            raise LapEngineError("sectors must be at least 1")
        self._travel = _TravelTable(
            rack, -0.5 * rack.bumpstop_travel_m, rack.bumpstop_travel_m, self.config.travel_table_points
        )

    # ── manifest-derived constants ───────────────────────────────────────
    def _constants(self, manifest: VehicleTruthManifest) -> dict:
        manifest.require_all(LAP_ENGINE_REQUIRED)
        mass = manifest.value("mass_kg")
        wdf = manifest.value("weight_dist_front")
        if not 0.0 < wdf < 1.0:
            raise LapEngineError(f"weight_dist_front must be a fraction in (0, 1), got {wdf}")
        k_roll_f = manifest.value("roll_stiffness_front_nm_per_rad")
        k_roll_r = manifest.value("roll_stiffness_rear_nm_per_rad")
        if k_roll_f < 0.0 or k_roll_r < 0.0 or (k_roll_f + k_roll_r) <= 0.0:
            raise LapEngineError("roll stiffness must be non-negative and not both zero")
        consts = {
            "mass": mass,
            "wdf": wdf,
            "h": manifest.value("cg_height_m"),
            "wheelbase": manifest.value("wheelbase_m"),
            "track_f": manifest.value("track_width_front_m"),
            "track_r": manifest.value("track_width_rear_m"),
            "k_spring_f": manifest.value("spring_rate_front_n_per_m"),
            "k_spring_r": manifest.value("spring_rate_rear_n_per_m"),
            "k_bump_f": manifest.value("bumpstop_rate_front_n_per_m"),
            "k_bump_r": manifest.value("bumpstop_rate_rear_n_per_m"),
            "bump_travel_f": manifest.value("bumpstop_travel_front_m"),
            "bump_travel_r": manifest.value("bumpstop_travel_rear_m"),
            "ride_f": manifest.value("ride_height_front_m"),
            "ride_r": manifest.value("ride_height_rear_m"),
            "cla_f": manifest.value("aero_cla_front_m2"),
            "cla_r": manifest.value("aero_cla_rear_m2"),
            "cda": manifest.value("aero_cda_m2"),
            "power": manifest.value("engine_power_w"),
            "drive_max": manifest.value("drive_force_max_n"),
            "brake_max": manifest.value("brake_force_max_n"),
            "brake_balance": manifest.value("brake_balance_front"),
            "mu_scale_f": manifest.value("tire_mu_scale_front"),
            "mu_scale_r": manifest.value("tire_mu_scale_rear"),
            "camber_f": manifest.value("camber_front_rad"),
            "camber_r": manifest.value("camber_rear_rad"),
            "unsprung": manifest.value("unsprung_mass_kg"),
            "k_roll_f": k_roll_f,
            "k_roll_r": k_roll_r,
        }
        # Installation ratio: spring (and bump stop) travel divided by wheel travel.
        # A car that states one per axle uses it in place of the rack sweep's motion
        # ratio for the spring and the bump stop. A car that states none keeps the
        # rack figure the engine has always used, and the run records which of the
        # two it used so a stated ratio can never be mistaken for the geometry.
        rack_ir_f = self._travel.motion_ratio_at("FR", 0.0)
        rack_ir_r = self._travel.motion_ratio_at("RR", 0.0)
        stated_f = manifest.quantities.get("installation_ratio_front")
        stated_r = manifest.quantities.get("installation_ratio_rear")
        for label, quantity in (("front", stated_f), ("rear", stated_r)):
            if quantity is not None and not 0.0 < quantity.value <= 1.5:
                raise LapEngineError(
                    "installation_ratio_%s must be a ratio in (0, 1.5], got %g"
                    % (label, quantity.value)
                )
        consts["ir_f"] = rack_ir_f if stated_f is None else stated_f.value
        consts["ir_r"] = rack_ir_r if stated_r is None else stated_r.value
        consts["ir_source"] = "manifest" if (stated_f is not None or stated_r is not None) else "rack_sweep"
        consts["ir_stated"] = {
            "front": None if stated_f is None else float(stated_f.value),
            "rear": None if stated_r is None else float(stated_r.value),
        }
        # Drive layout: which axle's remaining grip limits the drive force. A manifest that states
        # none keeps the rear-drive limit this engine has always applied, and the run reports that
        # it did (truth_registry.VehicleTruthManifest.drive_basis).
        drive = manifest.drive
        consts["drive_layout"] = "RWD" if drive is None else drive.layout.value
        consts["drive_split"] = (
            None if drive is None or drive.torque_split_front is None else float(drive.torque_split_front.value)
        )
        consts["drive_stated"] = drive is not None
        if manifest.aero_map is not None:
            # a supplied map replaces the constant coefficients; at the static ride
            # height here, per node from the carried travel inside solve()
            evaluator = AeroMapEvaluator(manifest.aero_map)
            try:
                cla_f0, cla_r0 = evaluator.cla(consts["ride_f"], consts["ride_r"])
            except AeroMapRangeError as exc:
                raise LapEngineError(f"aero map refused at the static ride height: {exc}") from exc
            consts["cla_f"], consts["cla_r"] = cla_f0, cla_r0
            consts["_aero_eval"] = evaluator
        return consts

    def _static_corner_loads(self, c: dict) -> np.ndarray:
        weight = c["mass"] * self.config.gravity
        front = 0.5 * weight * c["wdf"]
        rear = 0.5 * weight * (1.0 - c["wdf"])
        return np.array([front, front, rear, rear], dtype=float)

    def _wheel_rates(self, c: dict) -> Tuple[float, float]:
        return c["k_spring_f"] * c["ir_f"] * c["ir_f"], c["k_spring_r"] * c["ir_r"] * c["ir_r"]

    def _top_speed(self, c: dict) -> float:
        """Power- and thrust-limited top speed on a straight, from the manifest."""
        limits = []
        if c["cda"] > 0.0 and c["power"] > 0.0:
            limits.append((2.0 * c["power"] / (self.config.rho * c["cda"])) ** (1.0 / 3.0))
        if c["cda"] > 0.0 and c["drive_max"] > 0.0:
            limits.append(math.sqrt(2.0 * c["drive_max"] / (self.config.rho * c["cda"])))
        if not limits:
            raise LapEngineError("cannot bound the top speed: aero drag area must be positive")
        return float(min(limits))

    def _base_lltd(self, c: dict) -> float:
        return c["k_roll_f"] / (c["k_roll_f"] + c["k_roll_r"])

    # ── loads ────────────────────────────────────────────────────────────
    def _az_at(self, node: int, speed: float) -> float:
        """Effective vertical acceleration at one node, without building an array."""
        return (
            self.config.gravity * float(self.track.cos_grade[node]) * math.cos(float(self.track.banking[node]))
            + speed * speed * float(self.track.kappa_vert[node])
        )

    def _corner_loads(
        self,
        c: dict,
        node: int,
        speed: float,
        a_y: float,
        a_x: float,
        lltd: float,
    ) -> Tuple[float, float, float, float]:
        vertical = c["mass"] * self._az_at(node, speed)
        aero = 0.5 * self.config.rho * speed * speed
        long_transfer = c["mass"] * a_x * c["h"] / c["wheelbase"]
        cla_f, cla_r = c["cla_f"], c["cla_r"]
        nodal = c.get("_cla_nodes")
        if nodal is not None:
            cla_f, cla_r = float(nodal[0][node]), float(nodal[1][node])
        n_front = vertical * c["wdf"] + aero * cla_f - long_transfer
        n_rear = vertical * (1.0 - c["wdf"]) + aero * cla_r + long_transfer
        track_f = c["track_f"]
        track_r = c["track_r"]
        lat_f = c["mass"] * a_y * c["h"] * lltd / track_f
        lat_r = c["mass"] * a_y * c["h"] * (1.0 - lltd) / track_r
        # Wheel-lift limit, inlined from shared/lateral_transfer.py: same operations in the
        # same order, so the loads are unchanged to the bit. It is inlined because this runs
        # once per corner-load evaluation - about 56,000 times on a Spa lap - and in the
        # common case neither axle lifts, which the first test settles with four comparisons.
        cap_f = (n_front if n_front > 0.0 else 0.0) / 2.0
        cap_r = (n_rear if n_rear > 0.0 else 0.0) / 2.0
        if lat_f < -cap_f or lat_f > cap_f or lat_r < -cap_r or lat_r > cap_r:
            d_lat_f = lat_f
            d_lat_r = lat_r
            if lat_f < -cap_f:
                lat_f = -cap_f
            elif lat_f > cap_f:
                lat_f = cap_f
            if lat_r < -cap_r:
                lat_r = -cap_r
            elif lat_r > cap_r:
                lat_r = cap_r
            unmet_f = (d_lat_f - lat_f) * track_f
            unmet_r = (d_lat_r - lat_r) * track_r
            if unmet_f != 0.0:
                lat_r = lat_r + unmet_f / track_r
                if lat_r < -cap_r:
                    lat_r = -cap_r
                elif lat_r > cap_r:
                    lat_r = cap_r
            if unmet_r != 0.0:
                lat_f = lat_f + unmet_r / track_f
                if lat_f < -cap_f:
                    lat_f = -cap_f
                elif lat_f > cap_f:
                    lat_f = cap_f
        return (
            n_front / 2.0 - lat_f,
            n_front / 2.0 + lat_f,
            n_rear / 2.0 - lat_r,
            n_rear / 2.0 + lat_r,
        )

    def _camber(self, corner_index: int, travel_m: float) -> float:
        corner = CORNERS[corner_index]
        return self._travel.camber_at(corner, travel_m)

    def _corner_capacity(self, c: dict, k: int, fz: float, camber) -> float:
        """Peak lateral capacity of one tyre: mu_y(Fz, camber) * Fz, scaled by the manifest factor."""
        if fz <= 1.0:
            return 0.0
        tire = self.tire_front if k < 2 else self.tire_rear
        scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
        return tire.mu_y(fz, float(camber[k])) * fz * scale

    def _capacity(self, c: dict, loads: Tuple[float, ...], camber) -> Tuple[float, float]:
        """Peak lateral capacity per axle: sum of mu_y(Fz, camber) * Fz over its two tyres."""
        front = 0.0
        rear = 0.0
        for k in range(4):
            value = self._corner_capacity(c, k, float(loads[k]), camber)
            if k < 2:
                front += value
            else:
                rear += value
        return front, rear

    # ── limits ───────────────────────────────────────────────────────────
    def _rollover_limit(self, c: dict, vertical_accel: float, speed: float, cla_f: float, cla_r: float) -> float:
        """Rigid-body rollover threshold at one node, in m/s^2.

        Moments about the outer contact patches of the narrower track: the
        overturning moment is m * a_y * h, the restoring moment is (W + D) * t / 2,
        with W the vertical load the tyres already carry (mass times the effective
        vertical acceleration, so grade and banking are in it) and D the downforce
        at that node and speed. Solving for a_y gives

            a_y = t / (2 h) * (W + D) / m

        which is the familiar a_y / g = t / (2 h) when there is no downforce. The
        static form alone caps a winged car far below what it can hold: the FSAE
        preset reaches 2.26 g on the reference circuit against a static t / (2 h)
        of 1.92 g, because downforce more than doubles the load on its tyres there.
        Downforce is taken to act on the centreline at the CG height, so it enters
        here only as vertical load and adds no overturning moment of its own.
        """
        aero = 0.5 * self.config.rho * speed * speed
        n_total = c["mass"] * vertical_accel + aero * (cla_f + cla_r)
        t = min(c["track_f"], c["track_r"])
        return t / (2.0 * max(c["h"], 1e-9)) * max(n_total, 0.0) / c["mass"]

    def _lateral_limit(self, c: dict, node: int, speed: float, lltd: float, camber: np.ndarray) -> float:
        mass = c["mass"]
        hi = self.config.max_lateral_g * self.config.gravity

        def residual(a_y: float) -> float:
            loads = self._corner_loads(c, node, speed, a_y, 0.0, lltd)
            front, rear = self._capacity(c, loads, camber)
            # Steady-state yaw balance splits the lateral demand between the axles in
            # proportion to the static wheel loads, so each axle carries its own share
            # (front m a_y wdf, rear m a_y (1 - wdf)) and the axle that saturates first
            # sets the limit. Summing both axles' peak capacity instead asks the car to
            # hold a yaw moment nothing balances, and it hides roll stiffness
            # distribution: the sum moves only through tyre load sensitivity.
            front_share = front / (mass * c["wdf"])
            rear_share = rear / (mass * (1.0 - c["wdf"]))
            return min(front_share, rear_share) - a_y

        if residual(0.0) <= 0.0:
            tyre = 0.0
        elif residual(hi) > 0.0:
            tyre = hi
        else:
            lo = 0.0
            for _ in range(self.config.bisection_iterations):
                mid = 0.5 * (lo + hi)
                if residual(mid) > 0.0:
                    lo = mid
                else:
                    hi = mid
            tyre = 0.5 * (lo + hi)

        cla_f, cla_r = c["cla_f"], c["cla_r"]
        nodal = c.get("_cla_nodes")
        if nodal is not None:
            cla_f, cla_r = float(nodal[0][node]), float(nodal[1][node])
        roll = self._rollover_limit(c, self._az_at(node, speed), speed, cla_f, cla_r)
        return roll if roll < tyre else tyre

    def _longitudinal_limit(
        self, c: dict, node: int, speed: float, a_y: float, lltd: float, camber: np.ndarray, braking: bool
    ) -> float:
        mass = c["mass"]
        loads = self._corner_loads(c, node, speed, a_y, 0.0, lltd)
        capacity = self._capacity(c, loads, camber)
        # Friction ellipse, normalised the way the lateral limit is normalised. The axle carries a
        # lateral demand of mass * a_y * its share of the weight, and each tyre carries the part of
        # that demand its own capacity can take, so the normalised demand is the axle demand over the
        # axle capacity - the same quantity _lateral_limit solves for. That is what makes the two
        # limits agree: at the lateral limit the limiting axle sits at ratio 1 and has no
        # longitudinal capacity left.
        #
        # The per-corner form (per-corner demand over per-corner capacity) is equivalent only if the
        # demand is split the way the load is. This engine splits it evenly, mass * a_y * 0.5 * wdf
        # per corner, while the loads carry the transfer, and with that split the longitudinal limit
        # was not monotone in a_y: transferring load raised the outer tyre's capacity faster than its
        # share of the demand, so braking could improve as the car cornered harder.
        grip = 0.0
        grip_axle = [0.0, 0.0]
        for k in range(4):
            fz = float(loads[k])
            axle_cap = capacity[0] if k < 2 else capacity[1]
            if fz <= 1.0 or axle_cap <= 0.0:
                continue
            axle_demand = mass * a_y * (c["wdf"] if k < 2 else (1.0 - c["wdf"]))
            ratio = min(abs(axle_demand) / axle_cap, 1.0)
            tire = self.tire_front if k < 2 else self.tire_rear
            scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
            mu_x = tire.mu_x(fz, float(camber[k])) * scale
            spare = mu_x * fz * math.sqrt(max(0.0, 1.0 - ratio * ratio))
            grip += spare
            grip_axle[0 if k < 2 else 1] += spare
        bias = c["brake_balance"]
        if braking:
            front_axle = grip_axle[0] / max(bias, 1e-9)
            rear_axle = grip_axle[1] / max(1.0 - bias, 1e-9)
            return max(0.0, min(min(front_axle, rear_axle), c["brake_max"])) / mass
        power_limit = c["power"] / max(speed, 1.0)
        return max(0.0, min(self._drive_capacity(c, grip_axle), c["drive_max"], power_limit)) / mass

    def _drive_capacity(self, c: dict, grip_axle: List[float]) -> float:
        """Drive force the driven axle or axles can still put down, in N.

        ``grip_axle`` is the longitudinal capacity each axle has left after the lateral demand
        already on its tyres (front, rear), in N. Which of the two is available depends on the
        drive layout, and that is the whole of what a drive layout changes in this engine:

        * rear-wheel drive, and every manifest that states no layout: the rear axle. This is the
          engine's historical behaviour, so a car that states nothing is bit-identical.
        * front-wheel drive: the front axle.
        * all-wheel drive with a stated front share ``k``: each axle delivers its share, so the
          total is the smaller of ``front / k`` and ``rear / (1 - k)``.
        * all-wheel drive with no stated split: both axles, apportioned freely. No real centre
          differential can do that, so it is an upper bound on acceleration and the run says so.
        """
        layout = c["drive_layout"]
        if layout == "FWD":
            return float(grip_axle[0])
        if layout == "AWD":
            split = c["drive_split"]
            if split is None:
                return float(grip_axle[0] + grip_axle[1])
            return float(min(grip_axle[0] / split, grip_axle[1] / (1.0 - split)))
        return float(grip_axle[1])

    def _refresh_aero_nodes(self, c: dict, travel: np.ndarray) -> None:
        """Per-node CLA from the carried travel (previous pass). No-op without a map."""
        evaluator = c.get("_aero_eval")
        if evaluator is None:
            return
        n = travel.shape[1]
        cla_f = np.empty(n, dtype=float)
        cla_r = np.empty(n, dtype=float)
        for node in range(n):
            rf = c["ride_f"] - 0.5 * (float(travel[0, node]) + float(travel[1, node]))
            rr = c["ride_r"] - 0.5 * (float(travel[2, node]) + float(travel[3, node]))
            cla_f[node], cla_r[node] = evaluator.cla(rf, rr, clamp=True)
        c["_cla_nodes"] = (cla_f, cla_r)

    # ── solver ───────────────────────────────────────────────────────────
    def solve(self, manifest: VehicleTruthManifest) -> LapResult:
        c = self._constants(manifest)
        # the flag belongs to this run: a reused engine must not inherit the last run's warning
        self._rollover_capped = False
        validation = manifest.validate_manifest()
        warnings: List[str] = list(validation.epistemic_warnings)

        n = self.track.node_count
        ds = self.track.ds
        kappa_h = np.abs(self.track.kappa_horiz)
        kappa_v = self.track.kappa_vert
        base_lltd = self._base_lltd(c)
        v_cap = self._top_speed(c)
        static_fz = self._static_corner_loads(c)
        k_wheel_f, k_wheel_r = self._wheel_rates(c)

        # travel / camber / engagement state, carried between passes
        travel = np.zeros((4, n), dtype=float)
        lltd_node = np.full(n, base_lltd, dtype=float)
        self._refresh_aero_nodes(c, travel)

        v_lat = np.full(n, np.inf, dtype=float)
        v_crest = np.full(n, np.inf, dtype=float)
        speed = np.full(n, np.inf, dtype=float)
        passes_used = 0
        seam_speed_change = float("inf")
        pass_change = float("inf")

        for pass_index in range(self.config.max_passes):
            passes_used = pass_index + 1
            camber = np.zeros((4, n), dtype=float)
            for k in range(4):
                for node in range(n):
                    camber[k, node] = self._camber(k, float(travel[k, node]))

            for node in range(n):
                v_guess = speed[node] if math.isfinite(speed[node]) else v_cap
                if not math.isfinite(v_guess) or v_guess <= 0.0:
                    v_guess = v_cap
                v_guess = min(v_guess, v_cap)
                a_y_max = self._lateral_limit(c, node, v_guess, float(lltd_node[node]), camber[:, node])
                kh = float(kappa_h[node])
                v_lat[node] = math.sqrt(a_y_max / kh) if kh > 1e-9 else np.inf
                kv = float(kappa_v[node])
                if kv < -1e-9:
                    cos_grade = float(self.track.cos_grade[node])
                    bank = float(self.track.banking[node])
                    v_crest[node] = math.sqrt(
                        max(self.config.gravity * cos_grade * math.cos(bank) / (-kv), 0.0)
                    )
                else:
                    v_crest[node] = np.inf

            previous = speed.copy()
            seam_before = float(speed[0])
            # the passes only ever lower a speed, so the previous profile is a
            # valid upper bound and carrying it makes the iteration monotone
            speed = np.minimum(previous, np.minimum(np.minimum(v_lat, v_crest), v_cap))
            speed = np.where(np.isfinite(speed), speed, v_cap)

            # backward pass: braking, solved jointly rather than iterated.
            #
            # The braking capacity at a node depends on the node's own lateral acceleration,
            # a_y = v^2 kappa, which is the quantity this pass is trying to find. Evaluating the
            # capacity at the previous pass's speed and taking one step is a fixed-point iteration
            # whose convergence is not the same as the solution: near a saturated friction ellipse
            # the map moves the speed in the direction that raises the capacity it is competing
            # with, so the iterate can settle on a speed the joint frontier does not allow. Here the
            # reachability equation v^2 = v_next^2 + 2 a_x(v) ds is solved for v directly, with
            # a_x(v) taken on the frontier at that same v.
            for node in range(n - 1, -1, -1):
                nxt = (node + 1) % n
                v_next = float(speed[nxt])
                v_now = float(speed[node])
                lltd_here = float(lltd_node[node])
                kh_node = float(kappa_h[node])

                def reachable(v: float) -> float:
                    decel = self._longitudinal_limit(
                        c, node, v, v * v * kh_node, lltd_here, camber[:, node], braking=True
                    )
                    return math.sqrt(max(v_next * v_next + 2.0 * decel * ds, 0.0))

                if reachable(v_now) >= v_now:
                    continue
                lo = v_next if reachable(v_next) >= v_next else v_next
                hi = v_now
                for _ in range(48):
                    mid = 0.5 * (lo + hi)
                    if reachable(mid) >= mid:
                        lo = mid
                    else:
                        hi = mid
                speed[node] = 0.5 * (lo + hi)

            # forward pass: traction
            for node in range(n):
                nxt = (node + 1) % n
                a_y = speed[node] * speed[node] * float(kappa_h[node])
                accel = self._longitudinal_limit(
                    c, node, speed[node], a_y, float(lltd_node[node]), camber[:, node], braking=False
                )
                limit = math.sqrt(max(speed[node] ** 2 + 2.0 * accel * ds, 0.0))
                if limit < speed[nxt]:
                    speed[nxt] = limit

            # seam convergence: how far the seam speed moved across one full pass
            seam_speed_change = abs(float(speed[0]) - seam_before)
            pass_change = float(np.max(np.abs(speed - previous)))

            # refresh travel and bumpstop engagement for the next pass
            for node in range(n):
                a_y = speed[node] * speed[node] * float(kappa_h[node])
                loads = self._corner_loads(c, node, speed[node], a_y, 0.0, float(lltd_node[node]))
                delta = loads - static_fz
                for k in range(4):
                    k_wheel = k_wheel_f if k < 2 else k_wheel_r
                    travel_limit = c["bump_travel_f"] if k < 2 else c["bump_travel_r"]
                    ir_corner = c["ir_f"] if k < 2 else c["ir_r"]
                    k_bump_wheel = (c["k_bump_f"] if k < 2 else c["k_bump_r"]) * ir_corner * ir_corner
                    if k_wheel <= 0.0:
                        raise LapEngineError("wheel rate is zero; check spring rate and motion ratio")
                    linear = delta[k] / k_wheel
                    if linear <= travel_limit:
                        travel[k, node] = linear
                    else:
                        travel[k, node] = travel_limit + (delta[k] - k_wheel * travel_limit) / (
                            k_wheel + k_bump_wheel
                        )
                engaged_front = 0.5 * (
                    (travel[0, node] >= c["bump_travel_f"]) + (travel[1, node] >= c["bump_travel_f"])
                )
                engaged_rear = 0.5 * (
                    (travel[2, node] >= c["bump_travel_r"]) + (travel[3, node] >= c["bump_travel_r"])
                )
                mr_f = c["ir_f"]
                mr_r = c["ir_r"]
                bump_roll_f = engaged_front * 0.5 * c["k_bump_f"] * mr_f * mr_f * c["track_f"] ** 2
                bump_roll_r = engaged_rear * 0.5 * c["k_bump_r"] * mr_r * mr_r * c["track_r"] ** 2
                total = c["k_roll_f"] + c["k_roll_r"] + bump_roll_f + bump_roll_r
                lltd_node[node] = (
                    (c["k_roll_f"] + bump_roll_f) / total if total > 0.0 else base_lltd
                )

            self._refresh_aero_nodes(c, travel)

            if (
                pass_index > 0
                and seam_speed_change <= self.config.closure_tolerance_ms
                and pass_change <= self.config.closure_tolerance_ms
            ):
                break

        # Iteration convergence: v(0) and every node stopped moving between passes.
        iteration_converged = bool(
            math.isfinite(seam_speed_change)
            and math.isfinite(pass_change)
            and seam_speed_change <= self.config.closure_tolerance_ms
            and pass_change <= self.config.closure_tolerance_ms
        )
        finite = np.all(np.isfinite(speed)) and np.all(speed > 0.0)

        # final state at the converged profile
        camber_final = np.zeros((4, n), dtype=float)
        for k in range(4):
            for node in range(n):
                camber_final[k, node] = self._camber(k, float(travel[k, node]))

        # The start and end speeds are one segment apart, so their difference is reported as a
        # diagnostic and does not decide anything: on a circuit whose start/finish line sits inside
        # a braking or acceleration zone they differ by design.
        seam_gap_ms = float("nan")
        seam_gap_pct = float("nan")
        if finite and self.track.closed:
            seam_gap_ms = abs(float(speed[0]) - float(speed[-1]))
            seam_gap_pct = (
                100.0 * seam_gap_ms / float(speed[0]) if float(speed[0]) > 0.0 else float("nan")
            )

        # The start/finish segment is one more segment of the loop and must obey
        # the same longitudinal limit as every other one. That, and not the difference between the
        # two end speeds, is what makes a lap cyclic: moving the start/finish line to another node
        # leaves the lap time unchanged while it moves the end-speed difference, so the difference
        # cannot be the test.
        seam_excess_ms2 = float("nan")
        if finite and self.track.closed:
            a_y_seam = float(speed[-1]) ** 2 * float(kappa_h[-1])
            a_needed = (float(speed[0]) ** 2 - float(speed[-1]) ** 2) / (2.0 * ds)
            cap = self._longitudinal_limit(
                c,
                n - 1,
                float(speed[-1]),
                a_y_seam,
                float(lltd_node[-1]),
                camber_final[:, -1],
                braking=bool(a_needed < 0.0),
            )
            seam_excess_ms2 = max(0.0, abs(a_needed) - cap)

        # Physical closure: the seam segment is within the limit the rest of the lap obeys.
        seam_closed = bool(
            finite
            and self.track.closed
            and math.isfinite(seam_excess_ms2)
            and seam_excess_ms2 <= SEAM_EXCESS_TOLERANCE_MS2
        )
        # A run reports converged only when it converged and the lap closes. Reporting the first
        # while the second is false is how a lap that does not close came back looking like a result.
        solver_converged = bool(iteration_converged and seam_closed)
        lap_completed = bool(finite and solver_converged)
        if not finite:
            warnings.append(
                "the speed solution is non-finite or zero at one or more nodes; no lap time is reported"
            )
        elif not iteration_converged:
            warnings.append(
                "the seam speed was still moving by more than %.3f m/s per pass after %d passes; "
                "the lap time is not converged"
                % (self.config.closure_tolerance_ms, passes_used)
            )
        elif not seam_closed and not (
            math.isfinite(seam_excess_ms2) and seam_excess_ms2 > SEAM_EXCESS_TOLERANCE_MS2
        ):
            warnings.append(
                "the start/finish segment could not be evaluated against the car's longitudinal "
                "limit, so the lap is not reported as closed"
            )
        elif not seam_closed:
            warnings.append(
                "the lap does not close: the start/finish segment needs %.2f m/s2 more than the car "
                "can deliver. The profile is not cyclic, so the lap time is the integral of a lap "
                "the car cannot repeat" % seam_excess_ms2
            )

        corner_loads = np.zeros((4, n), dtype=float)
        lat_g = np.zeros(n, dtype=float)
        long_g = np.zeros(n, dtype=float)
        self._rollover_capped = False
        for node in range(n):
            a_y = speed[node] * speed[node] * float(kappa_h[node])
            a_x = 0.0
            if node + 1 < n:
                a_x = (speed[node + 1] ** 2 - speed[node] ** 2) / (2.0 * ds)
            corner_loads[:, node] = self._corner_loads(
                c, node, speed[node], a_y, a_x, float(lltd_node[node])
            )
            lat_g[node] = a_y / self.config.gravity
            long_g[node] = a_x / self.config.gravity

        # The rollover cap is reported from the settled profile, not from any trial the
        # solver passed through on the way: a car whose final speeds never reach the
        # threshold must not carry the warning, and one that sits at the threshold must.
        for node in range(n):
            cla_f_node, cla_r_node = c["cla_f"], c["cla_r"]
            nodal = c.get("_cla_nodes")
            if nodal is not None:
                cla_f_node, cla_r_node = float(nodal[0][node]), float(nodal[1][node])
            roll = self._rollover_limit(c, self._az_at(node, speed[node]), speed[node], cla_f_node, cla_r_node)
            if abs(float(lat_g[node]) * self.config.gravity) >= roll * (1.0 - 1e-6):
                self._rollover_capped = True
                break

        # Per-segment time at the mean of the segment's end speeds. That is exact
        # for the constant-acceleration segment the solver assumes
        # (t = 2 ds / (v0 + v1)), and it does not depend on which end of the
        # segment the integration is anchored to.
        segment_speed = 0.5 * (speed + np.roll(speed, -1))
        with np.errstate(divide="ignore", invalid="ignore"):
            lap_time = float(np.sum(ds / segment_speed)) if finite else None
        if lap_time is not None and not math.isfinite(lap_time):
            lap_time = None
            lap_completed = False

        sector_index = self.track.sector_index(self.config.sectors)
        sector_times = []
        sector_edges = []
        if lap_time is not None:
            for sector in range(self.config.sectors):
                mask = sector_index == sector
                sector_times.append(float(np.sum(ds / segment_speed[mask])))
                sector_edges.append(float(self.track.s[mask][0]))
        else:
            sector_times = [float("nan")] * self.config.sectors
            sector_edges = [float(self.track.s[sector_index == s][0]) if np.any(sector_index == s) else 0.0
                            for s in range(self.config.sectors)]

        ride_heights = np.zeros((4, n), dtype=float)
        bump_margin = np.zeros((4, n), dtype=float)
        for k in range(4):
            base_ride = c["ride_f"] if k < 2 else c["ride_r"]
            travel_limit = c["bump_travel_f"] if k < 2 else c["bump_travel_r"]
            ride_heights[k] = base_ride - travel[k]
            bump_margin[k] = travel_limit - travel[k]

        # understeer gradient at the static loads, from the tire models
        ca_f = 2.0 * self.tire_front.cornering_stiffness(static_fz[0], c["camber_f"])
        ca_r = 2.0 * self.tire_rear.cornering_stiffness(static_fz[2], c["camber_r"])
        weight_f = c["mass"] * self.config.gravity * c["wdf"]
        weight_r = c["mass"] * self.config.gravity * (1.0 - c["wdf"])
        if ca_f <= 0.0 or ca_r <= 0.0:
            raise LapEngineError("axle cornering stiffness is non-positive; check the tire models")
        understeer = (weight_f / ca_f - weight_r / ca_r) * self.config.gravity * (180.0 / math.pi)

        cla_f_used, cla_r_used = c["cla_f"], c["cla_r"]
        if c.get("_aero_eval") is not None:
            rf = c["ride_f"] - 0.5 * (travel[0] + travel[1])
            rr = c["ride_r"] - 0.5 * (travel[2] + travel[3])
            try:
                c["_aero_eval"].check_inside(rf, rr)
            except AeroMapRangeError as exc:
                raise LapEngineError(f"aero map refused: {exc}") from exc
            cla_f_used = float(np.mean(c["_cla_nodes"][0]))
            cla_r_used = float(np.mean(c["_cla_nodes"][1]))
            warnings.append(
                "AERO_MAP: downforce follows the supplied ride-height map (%s); balance is the lap mean"
                % manifest.aero_map.source_ref
            )
        downforce_total = cla_f_used + cla_r_used
        aero_balance = cla_f_used / downforce_total if downforce_total > 0.0 else 0.0

        # Per-node slip utilization (%), per-axle utilization (%) and active bottleneck regime
        camber_deg_arr = np.degrees(camber_final)
        slip_util = np.zeros((4, n), dtype=float)
        axle_util = np.zeros((2, n), dtype=float)
        axle_util_combined = np.zeros((2, n), dtype=float)
        regimes: List[str] = []
        for node in range(n):
            a_y = float(lat_g[node] * self.config.gravity)
            a_x = float(long_g[node] * self.config.gravity)
            loads_node = corner_loads[:, node]
            # The axle utilisation is measured where the cornering limit measured it: on the corner
            # loads at this node's a_y with no longitudinal transfer. On the solved loads, which do
            # include a_x, the two halves of the model disagree and an accelerating node reports an
            # axle at 141.7% of a capacity the limit never compared it against.
            loads_limit = self._corner_loads(
                c, node, float(speed[node]), a_y, 0.0, float(lltd_node[node])
            )
            cap_f, cap_r = self._capacity(
                c,
                (float(loads_limit[0]), float(loads_limit[1]), float(loads_limit[2]), float(loads_limit[3])),
                camber_final[:, node],
            )
            front_lat_demand = c["mass"] * abs(a_y) * c["wdf"]
            rear_lat_demand = c["mass"] * abs(a_y) * (1.0 - c["wdf"])
            axle_util[0, node] = 100.0 * front_lat_demand / max(cap_f, 1.0)
            axle_util[1, node] = 100.0 * rear_lat_demand / max(cap_r, 1.0)
            cap_f_combined, cap_r_combined = self._capacity(
                c,
                (float(loads_node[0]), float(loads_node[1]), float(loads_node[2]), float(loads_node[3])),
                camber_final[:, node],
            )
            front_util = front_lat_demand / max(cap_f_combined, 1.0)
            rear_util = rear_lat_demand / max(cap_r_combined, 1.0)
            axle_util_combined[0, node] = 100.0 * front_util
            axle_util_combined[1, node] = 100.0 * rear_util
            for k in range(4):
                fz = float(loads_node[k])
                if fz <= 1.0:
                    slip_util[k, node] = 100.0
                    continue
                tire = self.tire_front if k < 2 else self.tire_rear
                scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
                fy_cap = max(tire.mu_y(fz, float(camber_final[k, node])) * fz * scale, 1.0)
                fx_cap = max(tire.mu_x(fz, float(camber_final[k, node])) * fz * scale, 1.0)
                fy_dem = c["mass"] * abs(a_y) * (0.5 * c["wdf"] if k < 2 else 0.5 * (1.0 - c["wdf"]))
                fx_dem = c["mass"] * abs(a_x) * (
                    (c["brake_balance"] * 0.5 if a_x < 0.0 else 0.25)
                    if k < 2
                    else ((1.0 - c["brake_balance"]) * 0.5 if a_x < 0.0 else 0.25)
                )
                slip_util[k, node] = min(100.0, 100.0 * math.hypot(fy_dem / fy_cap, fx_dem / fx_cap))

            if np.any(bump_margin[:, node] < 0.0):
                regimes.append("BUMPSTOP_LIMITED")
            elif abs(float(lat_g[node])) >= 0.35 or v_lat[node] <= speed[node] + 0.5:
                # The cornering label keeps the combined-load comparison it has always used: at a
                # node under braking or acceleration, the axle carrying more of its capacity under
                # those loads is the axle the engineer is looking at, and on this car it is the rear
                # in every braking corner. It is deliberately not the limit-basis figure above,
                # which answers the narrower question the cornering limit asks; both numbers are in
                # the contract, each with the basis it is measured on, so the two can be read side
                # by side instead of being blended into one.
                if front_util >= rear_util:
                    regimes.append("CORNER_UNDERSTEER")
                else:
                    regimes.append("CORNER_OVERSTEER")
            elif float(long_g[node]) < -0.15:
                regimes.append("BRAKING")
            else:
                regimes.append("POWER")

        contact_nodes = int(np.count_nonzero(np.any(bump_margin < 0.0, axis=0)))
        if contact_nodes:
            k_deep, n_deep = np.unravel_index(int(np.argmin(bump_margin)), bump_margin.shape)
            warnings.append(
                "BUMPSTOP_CONTACT: a wheel is on its bump stop at %d of %d nodes; deepest %.1f mm past the stop "
                "start at %s, s = %.0f m. The run models the stop (added stiffness); it is a design limit, "
                "not a convergence failure."
                % (contact_nodes, n, -1000.0 * float(bump_margin[k_deep, n_deep]), CORNERS[int(k_deep)],
                   float(self.track.s[int(n_deep)]))
            )

        if self._rollover_capped:
            warnings.append(
                "LATERAL_G_LIMIT: at least one node's lateral acceleration was capped at the rigid-body "
                "rollover threshold a_y = t/(2h) * (W + D)/m, so the reported lateral g and lap time do not "
                "assume the car can corner past the point where its inside wheels lift."
            )

        return LapResult(
            lap_time_s=lap_time,
            speed_profile=speed,
            corner_loads=corner_loads,
            lat_g=lat_g,
            long_g=long_g,
            ride_heights=ride_heights,
            bumpstop_margin=bump_margin,
            sector_times_s=sector_times,
            sector_edges_s=sector_edges,
            solver_converged=solver_converged,
            seam_speed_change_ms=(
                float(seam_speed_change) if math.isfinite(seam_speed_change) else float("nan")
            ),
            seam_gap_ms=seam_gap_ms,
            seam_gap_pct=seam_gap_pct,
            seam_excess_ms2=seam_excess_ms2,
            seam_closed=seam_closed,
            lap_completed=lap_completed,
            solver_warnings=warnings,
            passes_used=passes_used,
            run_hash=validation.run_hash,
            confidence_tier=validation.confidence_tier.value,
            epistemic_warnings=validation.epistemic_warnings,
            understeer_gradient_deg_per_g=float(understeer),
            aero_balance_front=float(aero_balance),
            peak_lat_g=float(np.max(np.abs(lat_g))) if finite else float("nan"),
            peak_long_g=float(np.max(np.abs(long_g))) if finite else float("nan"),
            min_ground_clearance_m=float(np.min(ride_heights)),
            min_bumpstop_margin_m=float(np.min(bump_margin)),
            lltd_used=float(base_lltd),
            installation_ratio={
                "front": float(c["ir_f"]),
                "rear": float(c["ir_r"]),
                "source": c["ir_source"],
                "stated": dict(c["ir_stated"]),
            },
            track_length_m=float(self.track.length_m),
            wheel_travel=travel,
            camber_deg=camber_deg_arr,
            slip_utilization_pct=slip_util,
            axle_utilization_pct=axle_util,
            axle_utilization_combined_pct=axle_util_combined,
            bottleneck_regime=regimes,
            track_s_m=self.track.s.copy(),
        )

    def compute_ggv_envelope(self, manifest: VehicleTruthManifest, num_slices: int = 7) -> dict:
        """Coupled speed-indexed GGV envelope from 15 m/s to v_max."""
        c = self._constants(manifest)
        v_cap = self._top_speed(c)
        v_min = min(15.0, 0.5 * v_cap)
        speeds = np.linspace(v_min, v_cap, max(2, num_slices))
        base_lltd = self._base_lltd(c)
        camber = np.array(
            [c["camber_f"], c["camber_f"], c["camber_r"], c["camber_r"]],
            dtype=float,
        )
        mass = c["mass"]
        g = self.config.gravity

        def _flat_loads(speed_ms: float, a_y: float) -> Tuple[float, float, float, float]:
            vertical = mass * g
            aero = 0.5 * self.config.rho * speed_ms * speed_ms
            n_front = vertical * c["wdf"] + aero * c["cla_f"]
            n_rear = vertical * (1.0 - c["wdf"]) + aero * c["cla_r"]
            lat_f = mass * a_y * c["h"] * base_lltd / c["track_f"]
            lat_r = mass * a_y * c["h"] * (1.0 - base_lltd) / c["track_r"]
            lat_f, lat_r = limit_lateral_transfer(n_front, n_rear, c["track_f"], c["track_r"], lat_f, lat_r)
            return (
                0.5 * n_front - lat_f,
                0.5 * n_front + lat_f,
                0.5 * n_rear - lat_r,
                0.5 * n_rear + lat_r,
            )

        max_lat_g: List[float] = []
        max_accel_g: List[float] = []
        max_brake_g: List[float] = []
        rollover_limited = False

        for v in speeds:
            v_f = float(v)
            hi = self.config.max_lateral_g * g

            def _res(a_y: float) -> float:
                loads = _flat_loads(v_f, a_y)
                cf, cr = self._capacity(c, loads, camber)
                return (cf + cr) - mass * a_y

            if _res(0.0) <= 0.0:
                ay_max = 0.0
            elif _res(hi) > 0.0:
                ay_max = hi
            else:
                lo, r_hi = 0.0, hi
                for _ in range(self.config.bisection_iterations):
                    mid = 0.5 * (lo + r_hi)
                    if _res(mid) > 0.0:
                        lo = mid
                    else:
                        r_hi = mid
                ay_max = 0.5 * (lo + r_hi)

            roll = self._rollover_limit(c, g, v_f, c["cla_f"], c["cla_r"])
            if roll < ay_max:
                rollover_limited = True
                ay_max = roll

            loads0 = _flat_loads(v_f, 0.0)
            grip_x = 0.0
            for k in range(4):
                fz = float(loads0[k])
                if fz <= 1.0:
                    continue
                tire = self.tire_front if k < 2 else self.tire_rear
                scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
                grip_x += tire.mu_x(fz, float(camber[k])) * fz * scale

            drag = 0.5 * self.config.rho * v_f * v_f * c["cda"]
            power_force = c["power"] / max(v_f, 1.0)
            drive_net = max(0.0, min(grip_x, c["drive_max"], power_force) - drag)
            brake_net = max(0.0, min(grip_x, c["brake_max"]) + drag)

            max_lat_g.append(float(ay_max / g))
            max_accel_g.append(float(drive_net / (mass * g)))
            max_brake_g.append(float(brake_net / (mass * g)))

        return {
            "speed_ms": [float(s) for s in speeds],
            "max_lat_g": max_lat_g,
            "max_accel_g": max_accel_g,
            "max_brake_g": max_brake_g,
            "rollover_limited": rollover_limited,
        }
