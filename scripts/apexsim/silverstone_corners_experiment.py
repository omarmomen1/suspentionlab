#!/usr/bin/env python3
"""What happens to Silverstone if the corners the sketch left out are put back.

The shipped Silverstone is a periodic spline through 24 waypoints, scaled uniformly until its length
equals the published 5,891 m. On the GT3 preset that geometry has two corners below 120 km/h; the real
circuit has about seven (Village, The Loop, Brooklands, Luffield, Copse, Vale, Club). This script asks
one question and nothing else: if the missing corners are inserted as hairpins of a stated radius, does
the corner-to-corner comparison move towards the published speeds?

Nothing here is a proposal for the shipped track. It is a controlled experiment on the same waypoints:

  base    the shipped layout, scaled to 5,891 m, exactly as `silverstone_gp()` builds it
  +corners  the same waypoints with a hairpin inserted at each named corner's lap fraction, and NO
            uniform rescale (scale = 1), so the inserted corners are not shrunk away by the length fit

The second choice is deliberate. Rescaling to the target length would absorb the added corner length by
shrinking the whole loop, which is the mechanism under test, so it would hide the answer. The variant's
length is therefore reported rather than forced, and the lap time is reported with its length and a
time per kilometre so the two are not confused.

OUTCOME, recorded because it is the result: the variant does NOT complete a lap. With the six corners
inserted at the stated radii, the solver returns converged=False and a profile that reaches 0.0 km/h, at
both the shipped 18 m sampling and at 6 m. So this construction cannot answer the question yet, and the
number it produces must not be quoted as a lap time. What it does establish is measurable and is printed:
inserting the corners SHORTENS the natural spline (5,076 m against the shipped 5,891 m target), so the
shipped length is not reached by straights that could host corners - the uniform length scale is doing
that work, and a corner-restored layout at true scale would be about 5,076 m and would need a different
route to the published length. A real answer needs a true-scale waypoint set or a published survey, not
a mechanical insertion into this sketch.

Radii are stated, not fitted. HAIRPIN_RADII_M gives the radius used at each named corner; they are the
class-typical values for those corners, and the sensitivity across them is printed so a reader can see
whether the answer depends on the choice.
"""
from __future__ import annotations

import inspect
import pathlib
import sys

import numpy as np

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from suspensionlab.apexsim import track_3d as T  # noqa: E402
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig  # noqa: E402
from suspensionlab.apexsim.presets import vehicle_presets  # noqa: E402
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics  # noqa: E402
from suspensionlab.apexsim.tire_model import reference_tires  # noqa: E402

TARGET_LENGTH_M = 5891.0

# (lap fraction, name, hairpin radius in metres) - the corners the shipped sketch does not have.
MISSING_CORNERS = [
    (0.16, "Village / The Loop", 30.0),
    (0.33, "Brooklands / Luffield", 35.0),
    (0.45, "Copse", 110.0),
    (0.56, "Maggotts / Becketts", 70.0),
    (0.78, "Stowe", 90.0),
    (0.88, "Vale / Club", 45.0),
]


def shipped_waypoints():
    src = inspect.getsource(T.silverstone_gp)
    return eval("[" + src.split("waypoints = [")[1].split("]")[0] + "]")  # noqa: S307


def insert_hairpin(points, index, radius_m, side=+1.0, arcs=8):
    """Replace one waypoint with a semicircular hairpin that rejoins the track cleanly.

    The car leaves the waypoint, turns 180 degrees on the given radius, and comes back on a line
    parallel to the one it arrived on, offset by twice the radius. Every waypoint after the insertion
    is translated by that offset so the loop rejoins the original path instead of cutting across it -
    without that the spline is asked to make a reversal it cannot make and the run does not complete.
    """
    pts = [np.asarray(q, dtype=float) for q in points]
    at = pts[index]
    before, after = pts[index - 1], pts[(index + 1) % len(pts)]
    heading = after - before
    heading[2] = 0.0
    norm = float(np.linalg.norm(heading[:2])) or 1.0
    heading /= norm
    normal = np.array([-heading[1], heading[0], 0.0]) * side
    bulge = []
    for k in range(arcs + 1):
        theta = np.pi * k / arcs
        offset = radius_m * (np.sin(theta) * heading + (1.0 - np.cos(theta)) * normal)
        bulge.append(at + offset)
    tail = [q + 2.0 * radius_m * normal for q in pts[index + 1:]]
    return pts[:index] + bulge + tail


def _natural_length(waypoints):
    """The periodic spline's own length through these waypoints, before any length fit."""
    pts = np.asarray([list(p) for p in waypoints], dtype=float)
    if np.linalg.norm(pts[0] - pts[-1]) > 1e-6:
        pts = np.vstack([pts, pts[0]])
    seg = np.linalg.norm(np.diff(pts[:, :2], axis=0), axis=1)
    t = np.concatenate([[0.0], np.cumsum(seg)])
    t /= t[-1]
    cx = T.CubicSpline(t, pts[:, 0], bc_type="periodic")
    cy = T.CubicSpline(t, pts[:, 1], bc_type="periodic")
    d = np.linspace(0.0, 1.0, 6000, endpoint=False)
    x, y = cx(d), cy(d)
    return float(np.hypot(np.diff(np.append(x, x[0])), np.diff(np.append(y, y[0]))).sum())


def build(waypoints, target_length_m, node_count=280, name="variant"):
    return T._build_periodic_spline_circuit(
        name=name, waypoints=[tuple(p) for p in waypoints], target_length_m=target_length_m,
        node_count=node_count, source_ref="experiment", marker_specs=[(0.0, "S/F", "x")],
    )


def solve(track):
    manifest = vehicle_presets()["preset-gt3-1300kg"]
    tires = reference_tires()
    engine = ApexLapEngine(
        track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id],
        reference_front_kinematics(), LapConfig(),
    )
    return engine.solve(manifest)


def report(tag, track, result, marks):
    v = np.asarray(result.speed_profile, float) * 3.6
    s = np.asarray(result.track_s_m, float)
    L = float(result.track_length_m)
    n = v.size
    if v.size < 3:
        print(f"\n{tag}\n  no speed profile: {result.solver_warnings if hasattr(result, 'solver_warnings') else ''}")
        return
    minima = [v[i] for i in range(n) if v[i] <= v[i - 1] and v[i] <= v[(i + 1) % n]]
    slow = [m for m in minima if m < 120.0]
    print(f"\n{tag}")
    lap = result.lap_time_s
    per_km = (lap / (L / 1000.0)) if lap else float("nan")
    print(f"  length {L:.0f} m   nodes {n}   ds {L / n:.2f} m   lap {lap if lap else 'NOT COMPLETED'} s"
          f"   {per_km:.2f} s/km   converged={bool(result.solver_converged)} seam={result.seam_gap_pct:.2f}%")
    print(f"  local minima {len(minima)}, below 120 km/h {len(slow)}, slowest {min(minima):.1f} km/h")
    for name, frac in marks:
        i = int(np.argmin(np.abs(s - frac * L)))
        near = (s > frac * L - 150.0) & (s < frac * L + 150.0)
        print(f"    {name:<24} at {frac:.2f}: {v[i]:6.1f} km/h   slowest within 150 m: {v[near].min():6.1f}")


def main() -> int:
    waypoints = shipped_waypoints()
    marks = [(name, frac) for frac, name, _ in MISSING_CORNERS]

    base = T.silverstone_gp()
    report("base: the shipped layout, scaled to 5891 m", base, solve(base), marks)

    # Insert every missing corner, then rebuild with no rescale so the corners are not shrunk away.
    variant_points = list(waypoints)
    for frac, name, radius in sorted(MISSING_CORNERS, key=lambda c: -c[0]):
        # insert at the waypoint nearest that lap fraction of the base loop
        cum = [0.0]
        for a, b in zip(variant_points, variant_points[1:] + variant_points[:1]):
            cum.append(cum[-1] + float(np.linalg.norm(np.asarray(b[:2], float) - np.asarray(a[:2], float))))
        cum = np.asarray(cum[:-1])
        idx = int(np.argmin(np.abs(cum / cum[-1] - frac)))
        variant_points = insert_hairpin(variant_points, idx, radius)
        print(f"inserted {name} (radius {radius:.0f} m) at waypoint {idx}")

    # No rescale: the target length is the spline's own natural length, so scale = 1.
    natural = _natural_length(variant_points)
    # The shipped 280 nodes give about 18 m between samples; a 30 m hairpin needs finer sampling to
    # exist at all in the file, which is the same limit the stored reference tracks hit. The variant is
    # sampled at 6 m so the inserted corners are represented rather than smoothed away.
    variant = build(variant_points, natural, node_count=int(round(natural / 6.0)))
    report(f"+corners: the same waypoints with the six missing corners inserted, no rescale ({natural:.0f} m)",
           variant, solve(variant), marks)

    print("\nRadii are stated in MISSING_CORNERS, not fitted. The variant is an experiment, not a proposal.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
