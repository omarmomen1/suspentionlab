"""ApexSim 2.0 steering-rack sweep kinematics.

A deterministic double-wishbone front-view linkage solve on 3D hardpoints, with
the upright steered about its kingpin axis by the rack.

How the solve works
-------------------
Both wishbones rotate about axes parallel to the car's x axis (fore-aft), so a
rotation preserves every point's x coordinate. That reduces the rigid-upright
constraint to an exact two-dimensional problem in the y-z plane:

* the lower outer ball joint runs on a circle about the lower inner pivot,
* the upper outer ball joint runs on a circle about the upper inner pivot,
* the upright's lower-to-upper distance is fixed, so for any lower-arm angle the
  upper outer ball joint is the intersection of two circles (the upper arm's
  circle and the upright-length circle about the lower ball joint).

The lower-arm angle is solved for the requested wheel travel (the vertical
displacement of the contact patch), then the rack is solved from the tie-rod
length constraint by rotating the upright about the kingpin axis, and the whole
upright (contact patch, wheel centre, tie-rod outer) is carried by the same
rigid transform.

Outputs: camber, toe (per-wheel steer angle), motion ratio, instant-centre and
roll-centre height, Ackermann percentage, scrub radius and bumpstop clearance.

What is not modelled
--------------------
Wishbone fore-aft sweep (anti-dive / anti-squat), bushing compliance, chassis
flex, and caster-driven camber gain through steer. The linkage is rigid, which is
what makes left/right symmetry exact rather than approximate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

import numpy as np

from suspensionlab.apexsim.truth_registry import Provenance


class KinematicsError(ValueError):
    """The linkage cannot reach the requested state."""


@dataclass(frozen=True)
class Hardpoint:
    """A point in car coordinates: x forward, y to the right, z up (m)."""

    x: float
    y: float
    z: float

    def as_array(self) -> np.ndarray:
        return np.array([self.x, self.y, self.z], dtype=float)

    def mirrored(self) -> "Hardpoint":
        return Hardpoint(self.x, -self.y, self.z)


@dataclass(frozen=True)
class CornerHardpoints:
    """Hardpoints of one corner. For the left corner, mirror every y."""

    lower_inner_front: Hardpoint
    lower_inner_rear: Hardpoint
    lower_outer: Hardpoint
    upper_inner_front: Hardpoint
    upper_inner_rear: Hardpoint
    upper_outer: Hardpoint
    tie_rod_inner: Hardpoint
    tie_rod_outer: Hardpoint
    wheel_center: Hardpoint
    contact_patch: Hardpoint
    spring_chassis: Hardpoint
    spring_lower: Hardpoint
    bumpstop_contact: Hardpoint

    def mirrored(self) -> "CornerHardpoints":
        return CornerHardpoints(
            lower_inner_front=self.lower_inner_front.mirrored(),
            lower_inner_rear=self.lower_inner_rear.mirrored(),
            lower_outer=self.lower_outer.mirrored(),
            upper_inner_front=self.upper_inner_front.mirrored(),
            upper_inner_rear=self.upper_inner_rear.mirrored(),
            upper_outer=self.upper_outer.mirrored(),
            tie_rod_inner=self.tie_rod_inner.mirrored(),
            tie_rod_outer=self.tie_rod_outer.mirrored(),
            wheel_center=self.wheel_center.mirrored(),
            contact_patch=self.contact_patch.mirrored(),
            spring_chassis=self.spring_chassis.mirrored(),
            spring_lower=self.spring_lower.mirrored(),
            bumpstop_contact=self.bumpstop_contact.mirrored(),
        )

    def to_dict(self) -> dict:
        return {
            name: {"x": hp.x, "y": hp.y, "z": hp.z}
            for name, hp in (
                ("lower_inner_front", self.lower_inner_front),
                ("lower_inner_rear", self.lower_inner_rear),
                ("lower_outer", self.lower_outer),
                ("upper_inner_front", self.upper_inner_front),
                ("upper_inner_rear", self.upper_inner_rear),
                ("upper_outer", self.upper_outer),
                ("tie_rod_inner", self.tie_rod_inner),
                ("tie_rod_outer", self.tie_rod_outer),
                ("wheel_center", self.wheel_center),
                ("contact_patch", self.contact_patch),
                ("spring_chassis", self.spring_chassis),
                ("spring_lower", self.spring_lower),
                ("bumpstop_contact", self.bumpstop_contact),
            )
        }


@dataclass(frozen=True)
class Pose:
    """The solved state of one corner. Every field is computed, none is filled in."""

    side: str
    travel_m: float
    rack_m: float
    lower_angle_rad: float
    upper_angle_rad: float
    steer_rad: float
    camber_rad: float
    lower_outer: Tuple[float, float, float]
    upper_outer: Tuple[float, float, float]
    tie_rod_outer: Tuple[float, float, float]
    wheel_center: Tuple[float, float, float]
    contact_patch: Tuple[float, float, float]
    instant_center: Tuple[float, float]
    roll_center_height_m: float
    scrub_radius_m: float
    spring_length_m: float
    motion_ratio: float
    bumpstop_clearance_m: float


def _rot_x(point: np.ndarray, pivot: np.ndarray, angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    dy = point[1] - pivot[1]
    dz = point[2] - pivot[2]
    return np.array([point[0], pivot[1] + c * dy - s * dz, pivot[2] + s * dy + c * dz], dtype=float)


def _rotate_about_axis(
    point: np.ndarray, origin: np.ndarray, axis: np.ndarray, angle: float
) -> np.ndarray:
    norm = float(np.linalg.norm(axis))
    if norm <= 0.0:
        raise KinematicsError("kingpin axis has zero length")
    unit = axis / norm
    rel = point - origin
    c, s = math.cos(angle), math.sin(angle)
    return origin + rel * c + np.cross(unit, rel) * s + unit * float(np.dot(unit, rel)) * (1.0 - c)


def _line_intersection(
    p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], p4: Tuple[float, float]
) -> Optional[Tuple[float, float]]:
    """Intersection of line p1-p2 with line p3-p4 in the y-z plane, or None if parallel."""
    y1, z1 = p1
    y2, z2 = p2
    y3, z3 = p3
    y4, z4 = p4
    denom = (y1 - y2) * (z3 - z4) - (z1 - z2) * (y3 - y4)
    if abs(denom) < 1e-12:
        return None
    a = y1 * z2 - z1 * y2
    b = y3 * z4 - z3 * y4
    y = (a * (y3 - y4) - (y1 - y2) * b) / denom
    z = (a * (z3 - z4) - (z1 - z2) * b) / denom
    return float(y), float(z)


class RackSweepKinematics:
    """Rack-and-wheel-travel response surfaces for one axle."""

    def __init__(
        self,
        right: CornerHardpoints,
        *,
        label: str,
        wheelbase_m: float,
        track_width_m: float,
        camber_static_rad: float,
        bumpstop_travel_m: float,
        bumpstop_clearance_static_m: float,
        provenance: Provenance,
        source_ref: str,
    ) -> None:
        if not source_ref:
            raise KinematicsError("hardpoints must name their source")
        if wheelbase_m <= 0.0 or track_width_m <= 0.0:
            raise KinematicsError("wheelbase and track width must be positive")
        if bumpstop_travel_m <= 0.0:
            raise KinematicsError("bumpstop travel must be positive")
        if bumpstop_clearance_static_m < 0.0:
            raise KinematicsError("bumpstop clearance must be non-negative")

        self.right = right
        self.left = right.mirrored()
        self.label = label
        self.wheelbase_m = float(wheelbase_m)
        self.track_width_m = float(track_width_m)
        self.camber_static_rad = float(camber_static_rad)
        self.bumpstop_travel_m = float(bumpstop_travel_m)
        self.bumpstop_clearance_static_m = float(bumpstop_clearance_static_m)
        self.provenance = provenance
        self.source_ref = source_ref

        self._ref_right = self._reference_geometry(right)
        self._ref_left = self._reference_geometry(self.left)
        self._cache: Dict[Tuple[str, float, float], Pose] = {}
        # a linkage that cannot sit at zero travel is broken, and must say so now
        self._solve("right", 0.0, 0.0)

    # ── reference geometry ───────────────────────────────────────────────
    @staticmethod
    def _reference_geometry(hp: CornerHardpoints) -> dict:
        lower_pivot = 0.5 * (hp.lower_inner_front.as_array() + hp.lower_inner_rear.as_array())
        upper_pivot = 0.5 * (hp.upper_inner_front.as_array() + hp.upper_inner_rear.as_array())
        lower_radius = math.hypot(hp.lower_outer.y - lower_pivot[1], hp.lower_outer.z - lower_pivot[2])
        upper_radius = math.hypot(hp.upper_outer.y - upper_pivot[1], hp.upper_outer.z - upper_pivot[2])
        upright_dy = hp.upper_outer.y - hp.lower_outer.y
        upright_dz = hp.upper_outer.z - hp.lower_outer.z
        upright_yz = math.hypot(upright_dy, upright_dz)
        if lower_radius <= 0.0 or upper_radius <= 0.0 or upright_yz <= 0.0:
            raise KinematicsError("degenerate hardpoints: an arm or the upright has zero length")
        return {
            "lower_pivot": lower_pivot,
            "upper_pivot": upper_pivot,
            "lower_radius": lower_radius,
            "upper_radius": upper_radius,
            "upright_yz": upright_yz,
            "upright_dx": hp.upper_outer.x - hp.lower_outer.x,
            "tie_length": float(np.linalg.norm(hp.tie_rod_outer.as_array() - hp.tie_rod_inner.as_array())),
            "axis0": math.atan2(upright_dy, upright_dz),
            "contact_z0": hp.contact_patch.z,
            "upper_angle0": math.atan2(
                hp.upper_outer.y - upper_pivot[1], hp.upper_outer.z - upper_pivot[2]
            ),
        }

    def _ref(self, side: str) -> dict:
        return self._ref_right if side == "right" else self._ref_left

    def _hp(self, side: str) -> CornerHardpoints:
        return self.right if side == "right" else self.left

    def _upper_outer(self, lower_outer: np.ndarray, hp: CornerHardpoints, ref: dict) -> np.ndarray:
        """Circle-circle intersection for the upper ball joint, taking the upper branch."""
        cu = ref["upper_pivot"]
        r_u = ref["upper_radius"]
        r_l = ref["upright_yz"]
        dy = lower_outer[1] - cu[1]
        dz = lower_outer[2] - cu[2]
        d = math.hypot(dy, dz)
        if d > r_u + r_l + 1e-12 or d < abs(r_u - r_l) - 1e-12:
            raise KinematicsError(
                "the upright cannot be assembled at this travel: the arms cannot reach the ball joints"
            )
        a = (r_u * r_u - r_l * r_l + d * d) / (2.0 * d)
        h = math.sqrt(max(r_u * r_u - a * a, 0.0))
        base_y = cu[1] + a * dy / d
        base_z = cu[2] + a * dz / d
        perp_y = -dz / d
        perp_z = dy / d
        candidates = [
            (base_y + h * perp_y, base_z + h * perp_z),
            (base_y - h * perp_y, base_z - h * perp_z),
        ]
        uy, uz = max(candidates, key=lambda c: c[1])
        return np.array([lower_outer[0] + ref["upright_dx"], uy, uz], dtype=float)

    # ── the solve ────────────────────────────────────────────────────────
    def _contact_point(self, hp: CornerHardpoints, ref: dict, theta_l: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        lower_outer = _rot_x(hp.lower_outer.as_array(), ref["lower_pivot"], theta_l)
        upper_outer = self._upper_outer(lower_outer, hp, ref)
        axis = math.atan2(upper_outer[1] - lower_outer[1], upper_outer[2] - lower_outer[2])
        delta = axis - ref["axis0"]
        rel = hp.contact_patch.as_array() - hp.lower_outer.as_array()
        c, s = math.cos(delta), math.sin(delta)
        contact = lower_outer + np.array([rel[0], c * rel[1] - s * rel[2], s * rel[1] + c * rel[2]])
        return lower_outer, upper_outer, contact

    def _lower_angle_for_travel(self, hp: CornerHardpoints, ref: dict, travel_m: float) -> float:
        target_z = ref["contact_z0"] + travel_m

        def residual(theta_l: float) -> float:
            return float(self._contact_point(hp, ref, theta_l)[2][2] - target_z)

        lo, hi = -0.7, 0.7
        f_lo, f_hi = residual(lo), residual(hi)
        if f_lo * f_hi > 0.0:
            raise KinematicsError(
                f"wheel travel {travel_m:+.4f} m is outside the linkage's reachable range"
            )
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            f_mid = residual(mid)
            if abs(f_mid) < 1e-12 or (hi - lo) < 1e-14:
                break
            if f_lo * f_mid <= 0.0:
                hi = mid
            else:
                lo, f_lo = mid, f_mid
        return 0.5 * (lo + hi)

    def _solve(self, side: str, travel_m: float, rack_m: float) -> Pose:
        key = (side, round(float(travel_m), 9), round(float(rack_m), 9))
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        hp = self._hp(side)
        ref = self._ref(side)
        theta_l = self._lower_angle_for_travel(hp, ref, travel_m)
        lower_outer, upper_outer, contact = self._contact_point(hp, ref, theta_l)
        theta_u = math.atan2(
            upper_outer[1] - ref["upper_pivot"][1], upper_outer[2] - ref["upper_pivot"][2]
        ) - ref["upper_angle0"]

        kingpin = upper_outer - lower_outer
        rack_end = hp.tie_rod_inner.as_array() + np.array([0.0, float(rack_m), 0.0])
        tie_length = ref["tie_length"]

        def tie_residual(psi: float) -> float:
            tie_point = _rotate_about_axis(hp.tie_rod_outer.as_array(), lower_outer, kingpin, psi)
            return float(np.linalg.norm(tie_point - rack_end) - tie_length)

        lo, hi = -0.9, 0.9
        g_lo, g_hi = tie_residual(lo), tie_residual(hi)
        if g_lo * g_hi > 0.0:
            raise KinematicsError(
                f"rack travel {rack_m:+.4f} m is outside the steering's reachable range"
            )
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            g_mid = tie_residual(mid)
            if abs(g_mid) < 1e-13 or (hi - lo) < 1e-14:
                break
            if g_lo * g_mid <= 0.0:
                hi = mid
            else:
                lo, g_lo = mid, g_mid
        psi = 0.5 * (lo + hi)

        # one rigid transform carries the whole upright: arm rotation, then steer
        delta = math.atan2(
            upper_outer[1] - lower_outer[1], upper_outer[2] - lower_outer[2]
        ) - ref["axis0"]

        def carry(point: np.ndarray) -> np.ndarray:
            rel = point - hp.lower_outer.as_array()
            c, s = math.cos(delta), math.sin(delta)
            moved = lower_outer + np.array([rel[0], c * rel[1] - s * rel[2], s * rel[1] + c * rel[2]])
            return _rotate_about_axis(moved, lower_outer, kingpin, psi)

        contact = carry(hp.contact_patch.as_array())
        wheel_center = carry(hp.wheel_center.as_array())
        tie_outer = carry(hp.tie_rod_outer.as_array())

        # camber: upright axis tilt away from its design angle, plus static camber
        axis_angle = math.atan2(
            upper_outer[1] - lower_outer[1], upper_outer[2] - lower_outer[2]
        )
        camber = axis_angle - ref["axis0"] + self.camber_static_rad

        # motion ratio: d(spring length) / d(wheel travel), positive in bump
        h = 2e-4
        plus = self._spring_length(hp, ref, travel_m + h)
        minus = self._spring_length(hp, ref, travel_m - h)
        motion_ratio = -(plus - minus) / (2.0 * h)
        spring_length = self._spring_length(hp, ref, travel_m)

        # front-view instant centre and roll centre
        lo_yz = (float(lower_outer[1]), float(lower_outer[2]))
        li_yz = (float(ref["lower_pivot"][1]), float(ref["lower_pivot"][2]))
        uo_yz = (float(upper_outer[1]), float(upper_outer[2]))
        ui_yz = (float(ref["upper_pivot"][1]), float(ref["upper_pivot"][2]))
        ic = _line_intersection(li_yz, lo_yz, ui_yz, uo_yz)
        if ic is None:
            slope = 0.0 if abs(lo_yz[0] - li_yz[0]) < 1e-12 else (lo_yz[1] - li_yz[1]) / (lo_yz[0] - li_yz[0])
            instant_center = (float("inf"), float("inf"))
            rc_height = float(contact[2] + (0.0 - contact[1]) * slope)
        else:
            ic_y, ic_z = ic
            instant_center = (ic_y, ic_z)
            if abs(ic_y - contact[1]) < 1e-9:
                rc_height = float(ic_z)
            else:
                rc_height = float(
                    contact[2] + (0.0 - contact[1]) * (ic_z - contact[2]) / (ic_y - contact[1])
                )

        # scrub radius: kingpin axis where it meets the contact-patch plane
        if abs(upper_outer[2] - lower_outer[2]) < 1e-9:
            raise KinematicsError("kingpin axis is horizontal; scrub radius is undefined")
        t = (contact[2] - lower_outer[2]) / (upper_outer[2] - lower_outer[2])
        kingpin_ground_y = lower_outer[1] + t * (upper_outer[1] - lower_outer[1])
        scrub = float(kingpin_ground_y - contact[1])

        pose = Pose(
            side=side,
            travel_m=float(travel_m),
            rack_m=float(rack_m),
            lower_angle_rad=float(theta_l),
            upper_angle_rad=float(theta_u),
            steer_rad=float(psi),
            camber_rad=float(camber),
            lower_outer=tuple(float(v) for v in lower_outer),
            upper_outer=tuple(float(v) for v in upper_outer),
            tie_rod_outer=tuple(float(v) for v in tie_outer),
            wheel_center=tuple(float(v) for v in wheel_center),
            contact_patch=tuple(float(v) for v in contact),
            instant_center=instant_center,
            roll_center_height_m=rc_height,
            scrub_radius_m=scrub,
            spring_length_m=float(spring_length),
            motion_ratio=float(motion_ratio),
            bumpstop_clearance_m=float(self.bumpstop_clearance_static_m - travel_m),
        )
        self._cache[key] = pose
        return pose

    def _spring_length(self, hp: CornerHardpoints, ref: dict, travel_m: float) -> float:
        theta_l = self._lower_angle_for_travel(hp, ref, travel_m)
        spring_point = _rot_x(hp.spring_lower.as_array(), ref["lower_pivot"], theta_l)
        return float(np.linalg.norm(hp.spring_chassis.as_array() - spring_point))

    # ── public surface ───────────────────────────────────────────────────
    def pose(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> Pose:
        return self._solve(side, travel_m, rack_m)

    def camber(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> float:
        return self._solve(side, travel_m, rack_m).camber_rad

    def toe(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> float:
        return self._solve(side, travel_m, rack_m).steer_rad

    def motion_ratio(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> float:
        return self._solve(side, travel_m, rack_m).motion_ratio

    def roll_center_height(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> float:
        return self._solve(side, travel_m, rack_m).roll_center_height_m

    def scrub_radius(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> float:
        return self._solve(side, travel_m, rack_m).scrub_radius_m

    def bumpstop_clearance(self, travel_m: float, rack_m: float = 0.0, side: str = "right") -> float:
        return self._solve(side, travel_m, rack_m).bumpstop_clearance_m

    def ackermann_percent(self, rack_m: float) -> float:
        """Ackermann percentage at this rack travel, from the solved left/right steer angles."""
        if abs(rack_m) < 1e-9:
            return 0.0
        right = self._solve("right", 0.0, rack_m).steer_rad
        left = self._solve("left", 0.0, rack_m).steer_rad
        if right < 0.0:
            inner, outer = abs(left), abs(right)
        else:
            inner, outer = abs(right), abs(left)
        if inner <= 1e-6 or outer <= 1e-6:
            return 0.0
        average = 0.5 * (inner + outer)
        radius = self.wheelbase_m / math.tan(average)
        half_track = 0.5 * self.track_width_m
        if radius - half_track <= 1e-6:
            return 0.0
        inner_ideal = math.atan(self.wheelbase_m / (radius - half_track))
        outer_ideal = math.atan(self.wheelbase_m / (radius + half_track))
        denominator = inner_ideal - outer_ideal
        if abs(denominator) < 1e-9:
            return 0.0
        return float((inner - outer) / denominator * 100.0)

    def sweep(
        self,
        travels_m: Sequence[float],
        racks_m: Sequence[float],
        *,
        side: str = "right",
    ) -> dict:
        """2D response surfaces over wheel travel x rack displacement."""
        travels = np.asarray(travels_m, dtype=float)
        racks = np.asarray(racks_m, dtype=float)
        shape = (travels.size, racks.size)
        surfaces = {
            key: np.zeros(shape)
            for key in (
                "camber_rad",
                "toe_rad",
                "motion_ratio",
                "roll_center_height_m",
                "scrub_radius_m",
                "bumpstop_clearance_m",
            )
        }
        for i, travel in enumerate(travels):
            for j, rack in enumerate(racks):
                pose = self._solve(side, float(travel), float(rack))
                surfaces["camber_rad"][i, j] = pose.camber_rad
                surfaces["toe_rad"][i, j] = pose.steer_rad
                surfaces["motion_ratio"][i, j] = pose.motion_ratio
                surfaces["roll_center_height_m"][i, j] = pose.roll_center_height_m
                surfaces["scrub_radius_m"][i, j] = pose.scrub_radius_m
                surfaces["bumpstop_clearance_m"][i, j] = pose.bumpstop_clearance_m
        payload = {
            "travels_m": travels.tolist(),
            "racks_m": racks.tolist(),
            "side": side,
        }
        payload.update({k: v.tolist() for k, v in surfaces.items()})
        return payload

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "wheelbase_m": self.wheelbase_m,
            "track_width_m": self.track_width_m,
            "camber_static_rad": self.camber_static_rad,
            "bumpstop_travel_m": self.bumpstop_travel_m,
            "bumpstop_clearance_static_m": self.bumpstop_clearance_static_m,
            "hardpoints_right": self.right.to_dict(),
            "not_modelled": [
                "wishbone fore-aft sweep (anti-dive / anti-squat)",
                "bushing and chassis compliance",
                "caster-driven camber gain through steer",
            ],
        }


# ─────────────────────────────────────────────────────────────────────────────
# Reference geometry
# ─────────────────────────────────────────────────────────────────────────────


def reference_front_corner() -> CornerHardpoints:
    """A symmetric double-wishbone front corner, right side, in metres.

    Geometry only: unequal-length wishbones, an inboard upper ball joint, a
    steering arm that converges towards the car centreline (positive Ackermann)
    and a spring acting on the lower wishbone.
    """
    return CornerHardpoints(
        lower_inner_front=Hardpoint(0.20, 0.24, 0.12),
        lower_inner_rear=Hardpoint(-0.20, 0.24, 0.12),
        lower_outer=Hardpoint(0.00, 0.68, 0.12),
        upper_inner_front=Hardpoint(0.15, 0.30, 0.42),
        upper_inner_rear=Hardpoint(-0.15, 0.30, 0.42),
        upper_outer=Hardpoint(0.00, 0.62, 0.46),
        tie_rod_inner=Hardpoint(-0.12, 0.34, 0.24),
        tie_rod_outer=Hardpoint(-0.16, 0.60, 0.22),
        wheel_center=Hardpoint(0.00, 0.72, 0.30),
        contact_patch=Hardpoint(0.00, 0.76, 0.00),
        spring_chassis=Hardpoint(0.02, 0.32, 0.62),
        spring_lower=Hardpoint(0.00, 0.51, 0.12),
        bumpstop_contact=Hardpoint(0.00, 0.40, 0.30),
    )


def reference_front_kinematics() -> RackSweepKinematics:
    return RackSweepKinematics(
        reference_front_corner(),
        label="reference FSAE-style front axle",
        wheelbase_m=1.55,
        track_width_m=1.20,
        camber_static_rad=0.0,
        bumpstop_travel_m=0.035,
        bumpstop_clearance_static_m=0.030,
        provenance=Provenance.DERIVED,
        source_ref=(
            "reference double-wishbone geometry defined by its hardpoints in this module; "
            "representative FSAE-class proportions, not a measured chassis"
        ),
    )
