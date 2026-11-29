"""ApexSim 2.0 three-dimensional track geometry.

The track is arc-length parameterised. Every node carries

``s``            distance along the centreline (m)
``x``, ``y``     plan-view position (m)
``z``            elevation (m)
``kappa_horiz``  plan-view curvature dpsi/ds (1/m), positive turning left
``kappa_vert``   vertical curvature d(theta)/ds (1/m), positive in a compression
                 (concave up, load added) and negative over a crest (load removed)
``grade``        dz/ds (m/m)
``banking``      bank angle phi (rad)

Conventions that matter for the vertical load
---------------------------------------------
``theta = atan(grade)`` is the road pitch. The vertical curvature is
``kappa_vert = d(theta)/ds`` and the effective vertical acceleration at a node is

    a_z_eff(s, v) = g * cos(theta) * cos(phi_bank) + v^2 * kappa_vert(s)

which is exact for a circular vertical profile (``kappa_vert = 1/R``,
``theta = s/R``) and is the standard quasi-steady road-curvature term used in
lap simulation: the ``v^2 kappa_vert`` part is the centripetal requirement of
the road's vertical curvature, positive in a compression (the car is pushed
into the road) and negative over a crest (the road falls away from the car).

Downforce is coupled in at the same nodes:

    F_down(s, v) = 0.5 * rho * v^2 * ClA

so the total vertical load is ``m * a_z_eff + F_down``.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.interpolate import CubicSpline

from suspensionlab.apexsim.truth_registry import Provenance

GRAVITY = 9.80665  # m/s^2, standard gravity (CGPM 1901 definition)
AIR_DENSITY = 1.225  # kg/m^3, ISA sea level


class TrackGeometryError(ValueError):
    """The track channels are inconsistent or too sparse to differentiate."""


class Track3D:
    """Arc-length parameterised 3D track."""

    def __init__(
        self,
        *,
        name: str,
        s: Sequence[float],
        x: Sequence[float],
        y: Sequence[float],
        z: Sequence[float],
        kappa_horiz: Sequence[float],
        kappa_vert: Sequence[float],
        banking: Optional[Sequence[float]] = None,
        grade: Optional[Sequence[float]] = None,
        provenance: Provenance = Provenance.DERIVED,
        source_ref: str = "",
        closed: bool = True,
        survey_status: str = "ANALYTICAL_SYNTHETIC",
        corner_labels: Optional[Sequence[Dict[str, object]]] = None,
        sector_splits: Optional[Sequence[float]] = None,
    ) -> None:
        arrays = {
            "s": np.asarray(s, dtype=float),
            "x": np.asarray(x, dtype=float),
            "y": np.asarray(y, dtype=float),
            "z": np.asarray(z, dtype=float),
            "kappa_horiz": np.asarray(kappa_horiz, dtype=float),
            "kappa_vert": np.asarray(kappa_vert, dtype=float),
        }
        n = arrays["s"].size
        if n < 8:
            raise TrackGeometryError(f"{name}: a track needs at least 8 nodes, got {n}")
        for key, arr in arrays.items():
            if arr.shape != (n,):
                raise TrackGeometryError(f"{name}: channel '{key}' has {arr.size} nodes, expected {n}")
            if not np.all(np.isfinite(arr)):
                raise TrackGeometryError(f"{name}: channel '{key}' contains a non-finite value")
        if not np.all(np.diff(arrays["s"]) > 0.0):
            raise TrackGeometryError(f"{name}: s must be strictly increasing")

        bank = (
            np.zeros(n, dtype=float)
            if banking is None
            else np.asarray(banking, dtype=float)
        )
        if bank.shape != (n,):
            raise TrackGeometryError(f"{name}: banking has {bank.size} nodes, expected {n}")

        self.name = name
        self.provenance = provenance
        self.source_ref = source_ref
        self.closed = bool(closed)
        self.survey_status = str(survey_status)
        self.corner_labels: List[Dict[str, object]] = [dict(c) for c in corner_labels] if corner_labels else []
        self.sector_splits: List[float] = [float(v) for v in sector_splits] if sector_splits else []
        self.s = arrays["s"]
        self.x = arrays["x"]
        self.y = arrays["y"]
        self.z = arrays["z"]
        self.kappa_horiz = arrays["kappa_horiz"]
        self.kappa_vert = arrays["kappa_vert"]
        self.banking = bank

        if self.closed:
            self.ds = float(self.s[1] - self.s[0])
            if np.max(np.abs(np.diff(self.s) - self.ds)) > 1e-6 * max(1.0, abs(self.ds)):
                raise TrackGeometryError(f"{name}: node spacing must be uniform, got a varying ds")
            self.length_m = float(self.s[-1] + self.ds)
        else:
            self.ds = float(np.mean(np.diff(self.s)))
            self.length_m = float(self.s[-1])

        # grade is either supplied as part of the track definition (the exact
        # channel the curvature was integrated from) or derived from elevation.
        if grade is None:
            self.grade = self._derivative(self.z)
        else:
            self.grade = np.asarray(grade, dtype=float)
            if self.grade.shape != (n,):
                raise TrackGeometryError(f"{name}: grade has {self.grade.size} nodes, expected {n}")
            if not np.all(np.isfinite(self.grade)):
                raise TrackGeometryError(f"{name}: grade contains a non-finite value")
        self.theta = np.arctan(self.grade)
        self.cos_grade = 1.0 / np.sqrt(1.0 + self.grade * self.grade)

    # ── helpers ──────────────────────────────────────────────────────────
    def _derivative(self, values: np.ndarray) -> np.ndarray:
        if self.closed:
            # periodic central difference on a uniform grid
            return (np.roll(values, -1) - np.roll(values, 1)) / (2.0 * self.ds)
        return np.gradient(values, self.s)

    def __len__(self) -> int:
        return int(self.s.size)

    @property
    def node_count(self) -> int:
        return int(self.s.size)

    def peak_compression_node(self) -> int:
        """Node with the largest positive vertical curvature (deepest compression)."""
        return int(np.argmax(self.kappa_vert))

    def peak_crest_node(self) -> int:
        """Node with the most negative vertical curvature (biggest crest)."""
        return int(np.argmin(self.kappa_vert))

    # ── physics ──────────────────────────────────────────────────────────
    def az_effective(self, speed_ms: float) -> np.ndarray:
        """a_z_eff(s, v) = g cos(theta) cos(phi) + v^2 kappa_vert, in m/s^2."""
        v = float(speed_ms)
        if not math.isfinite(v):
            raise TrackGeometryError("speed must be finite")
        return (
            GRAVITY * self.cos_grade * np.cos(self.banking)
            + v * v * self.kappa_vert
        )

    def downforce(self, speed_ms: float, cla_m2: float, rho: float = AIR_DENSITY) -> np.ndarray:
        """0.5 * rho * v^2 * ClA at every node, in N."""
        v = float(speed_ms)
        if not math.isfinite(v) or v < 0.0:
            raise TrackGeometryError("speed must be finite and non-negative")
        return 0.5 * rho * v * v * float(cla_m2) * np.ones_like(self.s)

    def vertical_load(
        self,
        speed_ms: float,
        mass_kg: float,
        cla_m2: float,
        rho: float = AIR_DENSITY,
    ) -> np.ndarray:
        """Total vertical load m * a_z_eff + downforce, in N."""
        return mass_kg * self.az_effective(speed_ms) + self.downforce(speed_ms, cla_m2, rho)

    def wheels_airborne(self, speed_ms: float) -> np.ndarray:
        """Nodes where the road curvature asks for more than gravity can hold."""
        return self.az_effective(speed_ms) < 0.0

    def sector_index(self, sectors: int = 4) -> np.ndarray:
        """Assign each node to one of ``sectors`` equal-length sectors."""
        if sectors < 1:
            raise TrackGeometryError("sectors must be at least 1")
        fraction = self.s / self.length_m
        return np.minimum((fraction * sectors).astype(int), sectors - 1)

    # ── construction ─────────────────────────────────────────────────────
    @classmethod
    def from_curvature(
        cls,
        kappa_horiz: Sequence[float],
        kappa_vert: Sequence[float],
        *,
        ds: float,
        name: str,
        banking: Optional[Sequence[float]] = None,
        provenance: Provenance = Provenance.DERIVED,
        source_ref: str = "",
    ) -> "Track3D":
        """Build a closed track by integrating curvature channels.

        The plan-view heading is integrated from ``kappa_horiz`` and the pitch
        from ``kappa_vert``, so the resulting track has exactly the curvature
        that was supplied (the channels are not re-derived).
        """
        kh = np.asarray(kappa_horiz, dtype=float)
        kv = np.asarray(kappa_vert, dtype=float)
        if kh.shape != kv.shape:
            raise TrackGeometryError("kappa_horiz and kappa_vert must have the same length")
        if kh.size < 8:
            raise TrackGeometryError("a track needs at least 8 nodes")
        if ds <= 0:
            raise TrackGeometryError("ds must be positive")
        n = kh.size
        s = np.arange(n, dtype=float) * ds

        # plan view: heading integrated from horizontal curvature
        heading = np.cumsum(kh) * ds - kh[0] * ds
        heading -= heading[0]
        x = np.cumsum(np.cos(heading)) * ds
        y = np.cumsum(np.sin(heading)) * ds
        x -= x[0]
        y -= y[0]

        # elevation: pitch integrated from vertical curvature, z integrated from grade
        theta = np.cumsum(kv) * ds - kv[0] * ds
        theta -= theta[0]
        grade = np.tan(theta)
        z = np.cumsum(grade) * ds
        z -= z[0]

        return cls(
            name=name,
            s=s,
            x=x,
            y=y,
            z=z,
            kappa_horiz=kh,
            kappa_vert=kv,
            banking=banking,
            grade=grade,
            provenance=provenance,
            source_ref=source_ref,
            closed=True,
        )

    @classmethod
    def from_channels(
        cls,
        *,
        name: str,
        s: Sequence[float],
        x: Sequence[float],
        y: Sequence[float],
        z: Sequence[float],
        grade: Sequence[float],
        kappa_horiz: Sequence[float],
        kappa_vert: Sequence[float],
        banking: Optional[Sequence[float]] = None,
        provenance: Provenance = Provenance.DERIVED,
        source_ref: str = "",
        closed: bool = True,
    ) -> "Track3D":
        """Build from fully specified channels, without re-deriving any of them."""
        return cls(
            name=name, s=s, x=x, y=y, z=z, kappa_horiz=kappa_horiz, kappa_vert=kappa_vert,
            banking=banking, grade=grade, provenance=provenance, source_ref=source_ref, closed=closed,
        )

    @classmethod
    def from_points(
        cls,
        points: Sequence[Sequence[float]],
        *,
        ds: float,
        name: str,
        banking: Optional[Sequence[float]] = None,
        provenance: Provenance = Provenance.DERIVED,
        source_ref: str = "",
        closed: bool = True,
    ) -> "Track3D":
        """Resample a 3D polyline at uniform arc length and derive its curvatures."""
        pts = np.asarray(points, dtype=float)
        if pts.ndim != 2 or pts.shape[1] != 3:
            raise TrackGeometryError("points must be an (N, 3) array of x, y, z")
        if pts.shape[0] < 4:
            raise TrackGeometryError("at least 4 points are needed")
        if closed:
            if np.linalg.norm(pts[0] - pts[-1]) > 1e-9:
                pts = np.vstack([pts, pts[0]])
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        if np.any(seg <= 0.0):
            raise TrackGeometryError("consecutive points must not coincide")
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        total = float(cum[-1])
        n = max(8, int(round(total / ds)))
        if closed:
            s = np.linspace(0.0, total, n, endpoint=False)
        else:
            s = np.linspace(0.0, total, n)
        x = np.interp(s, cum, pts[:, 0])
        y = np.interp(s, cum, pts[:, 1])
        z = np.interp(s, cum, pts[:, 2])

        probe = cls(
            name=name,
            s=s,
            x=x,
            y=y,
            z=z,
            kappa_horiz=np.zeros(n),
            kappa_vert=np.zeros(n),
            banking=banking,
            provenance=provenance,
            source_ref=source_ref,
            closed=closed,
        )
        dx = probe._derivative(x)
        dy = probe._derivative(y)
        ddz = probe._derivative(z)
        ddx = probe._derivative(dx)
        ddy = probe._derivative(dy)
        denom_h = np.power(dx * dx + dy * dy, 1.5)
        if np.any(denom_h <= 1e-12):
            raise TrackGeometryError("plan-view curvature is undefined where the track stops moving")
        kappa_h = (dx * ddy - dy * ddx) / denom_h
        kappa_v = probe._derivative(np.arctan(ddz))
        return cls(
            name=name,
            s=s,
            x=x,
            y=y,
            z=z,
            kappa_horiz=kappa_h,
            kappa_vert=kappa_v,
            banking=banking,
            provenance=provenance,
            source_ref=source_ref,
            closed=closed,
        )

    def to_dict(self, max_profile_nodes: int = 400) -> dict:
        stride = max(1, int(math.ceil(self.node_count / max_profile_nodes)))
        default_sectors = [0.0, self.length_m / 3.0, 2.0 * self.length_m / 3.0]
        return {
            "name": self.name,
            "provenance": self.provenance.value,
            "survey_status": self.survey_status,
            "source_ref": self.source_ref,
            "closed": self.closed,
            "node_count": self.node_count,
            "length_m": self.length_m,
            "ds_m": self.ds,
            "max_compression_kappa_vert": float(np.max(self.kappa_vert)),
            "max_crest_kappa_vert": float(np.min(self.kappa_vert)),
            "max_grade": float(np.max(np.abs(self.grade))),
            "sector_splits": list(self.sector_splits) if self.sector_splits else default_sectors,
            "corner_labels": list(self.corner_labels),
            "profile": {
                "s_m": self.s[::stride].tolist(),
                "x_m": self.x[::stride].tolist(),
                "y_m": self.y[::stride].tolist(),
                "z_m": self.z[::stride].tolist(),
                "kappa_horiz": self.kappa_horiz[::stride].tolist(),
                "kappa_vert": self.kappa_vert[::stride].tolist(),
            },
        }


# ─────────────────────────────────────────────────────────────────────────────
# Reference tracks
# ─────────────────────────────────────────────────────────────────────────────


def flat_skidpad(radius_m: float = 40.0, ds: float = 1.0) -> Track3D:
    """Flat analytical circle: kappa_horiz = 1/R exactly, kappa_vert = 0."""
    if radius_m <= 0.0:
        raise TrackGeometryError("radius must be positive")
    circumference = 2.0 * math.pi * radius_m
    n = max(8, int(round(circumference / ds)))
    kappa = np.full(n, 1.0 / radius_m)
    zeros = np.zeros(n)
    return Track3D.from_curvature(
        kappa,
        zeros,
        ds=circumference / n,
        name=f"flat skidpad R={radius_m:g} m",
        provenance=Provenance.DERIVED,
        source_ref="analytical circle: kappa_horiz = 1/R, kappa_vert = 0",
    )


def elevation_circuit(ds: float = 2.0, elevation_amplitude_m: float = 10.0, elevation_cycles: int = 2) -> Track3D:
    """A closed oval circuit with a real elevation profile.

    Plan view: two 400 m straights and two 180 deg corners of 90 m radius, so the
    heading closes after exactly 2*pi radians. Elevation: z = A sin(2*pi*k*s/L),
    which is periodic, so the circuit closes in elevation too. The vertical
    curvature kappa_vert = z''/(1+z'^2) peaks in the compression and in the crest;
    every channel is computed analytically here rather than fitted to a track map.
    """
    straight = 400.0
    radius = 90.0
    corner_len = math.pi * radius
    length = 2.0 * straight + 2.0 * corner_len
    n = max(8, int(round(length / ds)))
    ds = length / n
    s = np.arange(n) * ds

    kappa_h = np.zeros(n)
    heading = np.zeros(n)
    x = np.zeros(n)
    y = np.zeros(n)
    for start in (straight, straight + corner_len + straight):
        mask = (s >= start) & (s < start + corner_len)
        kappa_h[mask] = 1.0 / radius

    segment_starts = [0.0, straight, straight + corner_len, straight + corner_len + straight]
    segment_ends = [straight, straight + corner_len, straight + corner_len + straight, length]
    px, py, psi = 0.0, 0.0, 0.0
    for index, (seg_start, seg_end) in enumerate(zip(segment_starts, segment_ends)):
        is_corner = index % 2 == 1
        mask = (s >= seg_start) & (s < seg_end)
        if not np.any(mask):
            continue
        local = s[mask] - seg_start
        if is_corner:
            psi_local = psi + local / radius
            heading[mask] = psi_local
            x[mask] = px + radius * (np.sin(psi_local) - math.sin(psi))
            y[mask] = py - radius * (np.cos(psi_local) - math.cos(psi))
            px = px + radius * (math.sin(psi + corner_len / radius) - math.sin(psi))
            py = py - radius * (math.cos(psi + corner_len / radius) - math.cos(psi))
            psi = psi + corner_len / radius
        else:
            heading[mask] = psi
            x[mask] = px + local * math.cos(psi)
            y[mask] = py + local * math.sin(psi)
            px = px + (seg_end - seg_start) * math.cos(psi)
            py = py + (seg_end - seg_start) * math.sin(psi)

    omega = 2.0 * math.pi * elevation_cycles / length
    z = elevation_amplitude_m * np.sin(omega * s)
    grade = elevation_amplitude_m * omega * np.cos(omega * s)
    z_second = -elevation_amplitude_m * omega * omega * np.sin(omega * s)
    kappa_v = z_second / (1.0 + grade * grade)

    return Track3D.from_channels(
        name="reference elevation circuit",
        s=s, x=x, y=y, z=z, grade=grade, kappa_horiz=kappa_h, kappa_vert=kappa_v,
        provenance=Provenance.DERIVED,
        source_ref=(
            "synthetic reference circuit defined analytically: 400 m straights, 90 m radius "
            f"corners, z = A sin(2 pi k s / L) with A = {elevation_amplitude_m:g} m and k = {elevation_cycles}. Geometry, not measured data."
        ),
    )


def _build_periodic_spline_circuit(
    *,
    name: str,
    waypoints: Sequence[Tuple[float, float, float]],
    target_length_m: float,
    node_count: int,
    source_ref: str,
    marker_specs: Sequence[Tuple[float, str, str]],
    sector_fractions: Sequence[float] = (0.0, 0.33, 0.68),
) -> Track3D:
    """Build a closed, smooth periodic cubic-spline 3D circuit from waypoints."""
    pts = np.asarray(waypoints, dtype=float)
    if np.linalg.norm(pts[0] - pts[-1]) > 1e-6:
        pts = np.vstack([pts, pts[0]])
    seg = np.linalg.norm(np.diff(pts[:, :2], axis=0), axis=1)
    t_wp = np.concatenate([[0.0], np.cumsum(seg)])
    t_wp /= t_wp[-1]

    cs_x = CubicSpline(t_wp, pts[:, 0], bc_type="periodic")
    cs_y = CubicSpline(t_wp, pts[:, 1], bc_type="periodic")
    cs_z = CubicSpline(t_wp, pts[:, 2], bc_type="periodic")

    dense_t = np.linspace(0.0, 1.0, 6000, endpoint=False)
    dx_d = cs_x(dense_t)
    dy_d = cs_y(dense_t)
    dseg = np.hypot(np.diff(np.append(dx_d, dx_d[0])), np.diff(np.append(dy_d, dy_d[0])))
    cum = np.concatenate([[0.0], np.cumsum(dseg)])
    scale = float(target_length_m) / float(cum[-1])

    s_targets = np.linspace(0.0, float(target_length_m), node_count, endpoint=False)
    tu = np.interp(s_targets, cum[:-1] * scale, dense_t)

    x = cs_x(tu) * scale
    y = cs_y(tu) * scale
    z = cs_z(tu)
    xp = cs_x(tu, 1) * scale
    yp = cs_y(tu, 1) * scale
    zp = cs_z(tu, 1)
    xpp = cs_x(tu, 2) * scale
    ypp = cs_y(tu, 2) * scale
    zpp = cs_z(tu, 2)

    sp = np.hypot(xp, yp)
    kh = (xp * ypp - yp * xpp) / np.maximum(sp ** 3, 1e-12)
    grade = zp / np.maximum(sp, 1e-12)
    spp = (xp * xpp + yp * ypp) / np.maximum(sp, 1e-12)
    dgrade_dt = (zpp * sp - zp * spp) / np.maximum(sp * sp, 1e-12)
    kv = np.clip((dgrade_dt / (1.0 + grade * grade)) / np.maximum(sp, 1e-12), -0.0025, 0.0025)

    corner_labels: List[Dict[str, object]] = []
    for frac, label, cname in marker_specs:
        s_m = float(frac) * float(target_length_m)
        idx = int(np.argmin(np.abs(s_targets - s_m)))
        corner_labels.append(
            {
                "label": label,
                "name": cname,
                "s_m": float(s_targets[idx]),
                "x_m": float(x[idx]),
                "y_m": float(y[idx]),
            }
        )

    sector_splits = [float(f) * float(target_length_m) for f in sector_fractions]
    return Track3D(
        name=name,
        s=s_targets,
        x=x,
        y=y,
        z=z,
        kappa_horiz=kh,
        kappa_vert=kv,
        grade=grade,
        provenance=Provenance.PUBLISHED_REF,
        source_ref=source_ref,
        closed=True,
        survey_status="REFERENCE_LAYOUT_NOT_LIDAR",
        corner_labels=corner_labels,
        sector_splits=sector_splits,
    )


def spa_francorchamps() -> Track3D:
    """Circuit de Spa-Francorchamps (7,004 m, ~102 m relief, published reference layout)."""
    waypoints = [
        (0.0, 0.0, 405.0),
        (210.0, -125.0, 402.0),
        (242.0, -160.0, 401.0),
        (244.0, -176.0, 400.0),
        (218.0, -188.0, 399.0),
        (135.0, -220.0, 393.0),
        (-50.0, -175.0, 375.0),
        (-185.0, -105.0, 392.0),
        (-280.0, -30.0, 415.0),
        (-410.0, 120.0, 442.0),
        (-555.0, 390.0, 466.0),
        (-535.0, 505.0, 476.0),
        (-490.0, 520.0, 477.0),
        (-468.0, 548.0, 476.0),
        (-418.0, 568.0, 474.0),
        (-325.0, 595.0, 471.0),
        (-235.0, 515.0, 456.0),
        (-170.0, 450.0, 446.0),
        (-162.0, 415.0, 443.0),
        (-210.0, 375.0, 439.0),
        (-130.0, 275.0, 426.0),
        (-10.0, 255.0, 418.0),
        (150.0, 305.0, 414.0),
        (295.0, 395.0, 426.0),
        (345.0, 412.0, 429.0),
        (376.0, 375.0, 430.0),
        (425.0, 388.0, 432.0),
        (508.0, 350.0, 434.0),
        (548.0, 275.0, 428.0),
        (502.0, 205.0, 423.0),
        (395.0, 110.0, 417.0),
        (230.0, 55.0, 412.0),
        (80.0, 75.0, 410.0),
        (18.0, 84.0, 408.0),
        (-12.0, 92.0, 408.0),
        (-28.0, 70.0, 407.0),
        (-8.0, 44.0, 406.0),
        (-20.0, 24.0, 406.0),
    ]
    markers = [
        (0.00, "S/F", "Start/Finish"),
        (0.06, "T1", "La Source"),
        (0.14, "T2-T4", "Eau Rouge / Raidillon"),
        (0.28, "S1", "Sector 1 (Kemmel)"),
        (0.32, "T5-T7", "Les Combes"),
        (0.41, "T8", "Bruxelles"),
        (0.51, "T10", "Pouhon"),
        (0.62, "T12-T13", "Fagnes"),
        (0.69, "S2", "Sector 2 (Stavelot)"),
        (0.72, "T15", "Stavelot"),
        (0.84, "T17", "Blanchimont"),
        (0.95, "T18-T19", "Bus Stop Chicane"),
    ]
    return _build_periodic_spline_circuit(
        name="Spa-Francorchamps GP (7004 m)",
        waypoints=waypoints,
        target_length_m=7004.0,
        node_count=300,
        source_ref="FIA published circuit length (7004 m) & elevation relief (~102 m); periodic cubic spline layout (REFERENCE_LAYOUT_NOT_LIDAR)",
        marker_specs=markers,
        sector_fractions=(0.0, 0.28, 0.69),
    )


def silverstone_gp() -> Track3D:
    """Silverstone GP Circuit (5,891 m, published reference layout)."""
    waypoints = [
        (0.0, 0.0, 152.0),
        (280.0, 20.0, 151.0),
        (410.0, 110.0, 150.0),
        (435.0, 175.0, 151.0),
        (365.0, 235.0, 152.0),
        (395.0, 295.0, 153.0),
        (495.0, 330.0, 154.0),
        (740.0, 310.0, 156.0),
        (875.0, 260.0, 155.0),
        (900.0, 175.0, 153.0),
        (845.0, 115.0, 152.0),
        (755.0, 55.0, 152.0),
        (670.0, -85.0, 154.0),
        (525.0, -255.0, 158.0),
        (445.0, -285.0, 159.0),
        (385.0, -350.0, 160.0),
        (315.0, -395.0, 158.0),
        (250.0, -460.0, 157.0),
        (40.0, -635.0, 151.0),
        (-155.0, -575.0, 147.0),
        (-225.0, -485.0, 146.0),
        (-245.0, -375.0, 145.0),
        (-165.0, -235.0, 148.0),
        (-95.0, -85.0, 151.0),
    ]
    markers = [
        (0.00, "S/F", "Hamilton Straight"),
        (0.08, "T1", "Abbey"),
        (0.16, "T3-T4", "Village / The Loop"),
        (0.28, "S1", "Sector 1 (Wellington)"),
        (0.33, "T6-T7", "Brooklands / Luffield"),
        (0.45, "T9", "Copse"),
        (0.56, "T10-T14", "Maggotts / Becketts"),
        (0.68, "S2", "Sector 2 (Hangar Straight)"),
        (0.78, "T15", "Stowe"),
        (0.88, "T16-T18", "Vale / Club"),
    ]
    return _build_periodic_spline_circuit(
        name="Silverstone GP (5891 m)",
        waypoints=waypoints,
        target_length_m=5891.0,
        node_count=280,
        source_ref="FIA published circuit length (5891 m); periodic cubic spline layout (REFERENCE_LAYOUT_NOT_LIDAR)",
        marker_specs=markers,
        sector_fractions=(0.0, 0.28, 0.68),
    )


def monza_gp() -> Track3D:
    """Autodromo Nazionale Monza GP (5,793 m, published reference layout)."""
    waypoints = [
        (0.0, 0.0, 162.0),
        (510.0, 0.0, 163.0),
        (552.0, 18.0, 163.0),
        (535.0, 55.0, 163.0),
        (485.0, 125.0, 164.0),
        (380.0, 290.0, 166.0),
        (255.0, 410.0, 168.0),
        (200.0, 442.0, 168.0),
        (150.0, 425.0, 168.0),
        (45.0, 430.0, 169.0),
        (-65.0, 380.0, 170.0),
        (-155.0, 260.0, 168.0),
        (-260.0, 130.0, 164.0),
        (-395.0, 65.0, 161.0),
        (-452.0, 100.0, 160.0),
        (-496.0, 74.0, 160.0),
        (-545.0, 35.0, 159.0),
        (-615.0, -135.0, 158.0),
        (-525.0, -215.0, 159.0),
        (-320.0, -180.0, 160.0),
        (-185.0, -45.0, 161.0),
    ]
    markers = [
        (0.00, "S/F", "Rettifilo Tribune"),
        (0.19, "T1-T2", "Prima Variante"),
        (0.28, "T3", "Curva Grande"),
        (0.36, "S1", "Sector 1"),
        (0.39, "T4-T5", "Variante della Roggia"),
        (0.49, "T6-T7", "Lesmo 1 & 2"),
        (0.67, "S2", "Sector 2"),
        (0.71, "T8-T10", "Variante Ascari"),
        (0.88, "T11", "Curva Alboreto (Parabolica)"),
    ]
    return _build_periodic_spline_circuit(
        name="Monza GP (5793 m)",
        waypoints=waypoints,
        target_length_m=5793.0,
        node_count=280,
        source_ref="FIA published circuit length (5793 m); periodic cubic spline layout (REFERENCE_LAYOUT_NOT_LIDAR)",
        marker_specs=markers,
        sector_fractions=(0.0, 0.36, 0.67),
    )


def fsae_endurance() -> Track3D:
    """Technical FSAE Endurance / Autocross Loop (1,450 m, published reference layout)."""
    waypoints = [
        (0.0, 0.0, 100.0),
        (95.0, 0.0, 100.5),
        (130.0, 35.0, 101.2),
        (100.0, 75.0, 102.0),
        (55.0, 60.0, 101.6),
        (35.0, 110.0, 102.5),
        (85.0, 150.0, 103.4),
        (15.0, 185.0, 103.8),
        (-65.0, 155.0, 102.8),
        (-95.0, 105.0, 101.5),
        (-45.0, 70.0, 100.8),
        (-95.0, 30.0, 100.2),
        (-55.0, -20.0, 99.8),
    ]
    markers = [
        (0.00, "S/F", "Launch / Timing Gate"),
        (0.18, "T1-T3", "Opening Hairpin Complex"),
        (0.35, "S1", "Sector 1 (Slalom Entry)"),
        (0.52, "T4-T6", "North Sweeper"),
        (0.70, "S2", "Sector 2 (Chicane)"),
        (0.86, "T7-T9", "South Hairpin"),
    ]
    return _build_periodic_spline_circuit(
        name="FSAE Endurance Technical Loop (1450 m)",
        waypoints=waypoints,
        target_length_m=1450.0,
        node_count=240,
        source_ref="FSAE technical endurance benchmark layout (1450 m); periodic cubic spline layout (REFERENCE_LAYOUT_NOT_LIDAR)",
        marker_specs=markers,
        sector_fractions=(0.0, 0.35, 0.70),
    )


def reference_tracks() -> Dict[str, Track3D]:
    return {
        "ref-flat-skidpad-40m": flat_skidpad(),
        "ref-elevation-circuit": elevation_circuit(),
        "ref-spa-francorchamps": spa_francorchamps(),
        "ref-silverstone-gp": silverstone_gp(),
        "ref-monza-gp": monza_gp(),
        "ref-fsae-endurance": fsae_endurance(),
    }
