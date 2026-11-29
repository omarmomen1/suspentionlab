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
from typing import Dict, Optional, Sequence, Tuple

import numpy as np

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
        return {
            "name": self.name,
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "closed": self.closed,
            "node_count": self.node_count,
            "length_m": self.length_m,
            "ds_m": self.ds,
            "max_compression_kappa_vert": float(np.max(self.kappa_vert)),
            "max_crest_kappa_vert": float(np.min(self.kappa_vert)),
            "max_grade": float(np.max(np.abs(self.grade))),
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


def reference_tracks() -> Dict[str, Track3D]:
    return {
        "ref-flat-skidpad-40m": flat_skidpad(),
        "ref-elevation-circuit": elevation_circuit(),
    }
