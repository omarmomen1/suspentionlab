"""Reproduce the Spa setup comparison quoted in the December 2026 licensing emails.

What this reproduces
--------------------
Two published ACC Ferrari 296 GT3 setups at Spa, run through ApexSim 2.0 on two
track geometries, on top of ``preset-gt3-1300kg``:

* TheTenths guide: springs 185,000 / 160,000 N/m, ARB 8 / 5, brake bias 54.5 %,
  ride 53 / 60 mm, camber -3.5 / -3.0 deg (not published, mapped).
* Sim Racing Setups: springs 201,562 / 165,182 N/m, ARB 5 / 4, brake bias 65 %,
  ride 53 / 60 mm, camber -4.0 / -3.5 deg, bumpstop 500 / 600 N/mm, travel 2 / 10 mm.

Geometry A: ``spa_francorchamps()`` from ``apexsim/track_3d.py``, the analytic
7,004 m spline layout.
Geometry B: the public Spa centreline (bacinger/f1-circuits ``be-1925``),
converted to metres, resampled at 10 m, curvature smoothed over 5 nodes.

Four figures, reproduced to the millisecond on master 714778b:

    spline     TheTenths 2:06.429   SRS 2:05.968   difference 0.461 s
    real       TheTenths 2:15.695   SRS 2:14.936   difference 0.759 s

Why the seam gap is printed on every run
----------------------------------------
The quasi-steady solver's convergence test watches the iteration, not the
physical closure of the lap, so a run can report ``solver_converged`` while its
start and finish speeds differ. On the spline layout the gap is 18.6 % of v(0)
on every setup; on the real centreline it is 1.03 %. ``seam_excess_ms2`` reads
0.0 in both cases, so it is not a working consistency check.

**The spline geometry must never be used for a lap-time claim until the closure
is fixed.** Any difference measured on it inherits an 18.6 % start/finish seam.

Modelling caveats
-----------------
ARB settings are mapped to roll stiffness by our own assumption (4000 / 2500
Nm/rad for 8 / 5, 2500 / 2000 for 5 / 4). That is a modelling choice, not a
measured bar rate. Single-knob probes on this model are first-order only: both
ARB and bumpstop act through roll stiffness distribution, and the lap limit is a
minimum over two axles, so responses are piecewise and do not add. See
``ablation-method.md`` in this directory for the method that would reconcile.

Usage
-----
    PYTHONPATH=src python3 scripts/licensing/spa_setup_comparison.py
"""

from __future__ import annotations

import json
import math

import numpy as np

from suspensionlab.apexsim import presets as pr
from suspensionlab.apexsim import rack_kinematics as rk
from suspensionlab.apexsim import tire_model as tm
from suspensionlab.apexsim import track_3d as t3
from suspensionlab.apexsim.lap_engine import ApexLapEngine
from suspensionlab.apexsim.truth_registry import Provenance, Quantity, SI_UNITS

SPA_CENTRELINE_SOURCE = "bacinger/f1-circuits be-1925 public centreline"

THETENTHS = {
    "spring_rate_front_n_per_m": 185000,
    "spring_rate_rear_n_per_m": 160000,
    "installation_ratio_front": 1.0,
    "installation_ratio_rear": 1.0,
    "roll_stiffness_front_nm_per_rad": 4000.0,
    "roll_stiffness_rear_nm_per_rad": 2500.0,
    "ride_height_front_m": 0.053,
    "ride_height_rear_m": 0.060,
    "brake_balance_front": 0.545,
    "camber_front_rad": math.radians(-3.5),
    "camber_rear_rad": math.radians(-3.0),
}

SRS = {
    "spring_rate_front_n_per_m": 201562,
    "spring_rate_rear_n_per_m": 165182,
    "installation_ratio_front": 1.0,
    "installation_ratio_rear": 1.0,
    "roll_stiffness_front_nm_per_rad": 2500.0,
    "roll_stiffness_rear_nm_per_rad": 2000.0,
    "ride_height_front_m": 0.053,
    "ride_height_rear_m": 0.060,
    "brake_balance_front": 0.650,
    "camber_front_rad": math.radians(-4.0),
    "camber_rear_rad": math.radians(-3.5),
    "bumpstop_rate_front_n_per_m": 500000.0,
    "bumpstop_rate_rear_n_per_m": 600000.0,
    "bumpstop_travel_front_m": 0.002,
    "bumpstop_travel_rear_m": 0.010,
}


def manifest_with_overrides(base, overrides):
    """Copy the preset, replacing the named quantities."""
    quantities = dict(base.quantities)
    for key, value in overrides.items():
        if key in quantities:
            quantities[key] = quantities[key].model_copy(update={"value": float(value)})
        else:
            quantities[key] = Quantity(
                value=float(value),
                unit=SI_UNITS.get(key, "-"),
                provenance=Provenance.USER_INPUT,
                source_ref="published sim setup, mapped",
            )
    return base.model_copy(update={"quantities": quantities})


def real_spa_track(centreline_path="/tmp/spa_f1.json", ds=10.0, smooth_nodes=5):
    """Build the real Spa centreline as a Track3D from the public polyline."""
    with open(centreline_path) as handle:
        payload = json.load(handle)
    coords = np.array(payload["features"][0]["geometry"]["coordinates"], dtype=float)
    if math.hypot(coords[0, 0] - coords[-1, 0], coords[0, 1] - coords[-1, 1]) < 1e-9:
        coords = coords[:-1]
    lat0 = coords[:, 1].mean()
    lon0 = coords[:, 0].mean()
    x = (coords[:, 0] - lon0) * 111320.0 * math.cos(math.radians(lat0))
    y = (coords[:, 1] - lat0) * 110540.0
    x_closed = np.r_[x, x[0]]
    y_closed = np.r_[y, y[0]]
    seg = np.hypot(np.diff(x_closed), np.diff(y_closed))
    cumulative = np.r_[0.0, np.cumsum(seg)]
    length = float(cumulative[-1])
    count = int(round(length / ds))
    step = length / count
    s = np.arange(count) * step
    xs = np.interp(s, cumulative, x_closed)
    ys = np.interp(s, cumulative, y_closed)
    heading = np.arctan2(np.roll(ys, -1) - np.roll(ys, 1), np.roll(xs, -1) - np.roll(xs, 1))
    heading = np.unwrap(np.concatenate([heading, heading[:1]]))[:-1]
    curvature = np.angle(np.exp(1j * (np.roll(heading, -1) - np.roll(heading, 1)))) / (2 * step)
    kernel = np.ones(smooth_nodes) / smooth_nodes
    curvature = np.convolve(
        np.concatenate([curvature[-smooth_nodes:], curvature, curvature[:smooth_nodes]]),
        kernel,
        mode="same",
    )[smooth_nodes:-smooth_nodes]
    return t3.Track3D(
        name="Spa real centreline",
        s=s,
        x=xs,
        y=ys,
        z=np.zeros(count),
        kappa_horiz=curvature,
        kappa_vert=np.zeros(count),
        banking=np.zeros(count),
        provenance=Provenance.DERIVED,
        source_ref=SPA_CENTRELINE_SOURCE,
        closed=True,
        survey_status="PUBLIC_CENTRELINE",
    )


def run(track, manifest, tire, rack):
    result = ApexLapEngine(track, tire, tire, rack).solve(manifest)
    return {
        "lap_s": round(result.lap_time_s, 3),
        "lap": "%d:%06.3f" % (int(result.lap_time_s // 60), result.lap_time_s % 60),
        "v0_ms": round(float(result.speed_profile[0]), 3),
        "v_end_ms": round(float(result.speed_profile[-1]), 3),
        "seam_gap_ms": round(result.seam_gap_ms, 3),
        "seam_gap_pct": round(result.seam_gap_pct, 3),
        "seam_excess_ms2": round(result.seam_excess_ms2, 3),
        "solver_converged": result.solver_converged,
        "passes_used": result.passes_used,
        "lltd_used": round(result.lltd_used, 3),
    }


def main():
    base = pr.gt3_preset()
    tires = tm.reference_tires()
    tire = tires["ref-gt3-18in-slick"]
    rack = rk.reference_front_kinematics()
    manifests = (
        ("preset", base),
        ("TheTenths", manifest_with_overrides(base, THETENTHS)),
        ("SRS", manifest_with_overrides(base, SRS)),
    )
    tracks = (("spline", t3.spa_francorchamps()), ("real_centreline", real_spa_track()))
    for track_name, track in tracks:
        for setup_name, manifest in manifests:
            row = {"track": track_name, "setup": setup_name}
            row.update(run(track, manifest, tire, rack))
            print(json.dumps(row))


if __name__ == "__main__":
    main()
