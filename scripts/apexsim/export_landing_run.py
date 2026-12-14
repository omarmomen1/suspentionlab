#!/usr/bin/env python3
"""Export one ApexSim 2.0 run for the landing page, with the run's own record attached.

The landing page must not carry a number it cannot back, so the flagship panel does not
draw a shape and call it a lap: it draws one real solve of the published GT3 preset on the
published Silverstone track, and it ships the solver's own record next to the curve
(converged, passes used, start/finish closure, confidence tier, run hash, build sha).

    python scripts/apexsim/export_landing_run.py --out frontend/lib/apexsimLandingRun.json

Nothing here edits a preset, a track or a tolerance. Re-running it on a new master
regenerates the file, and the run hash changes when the physics changes.

Why Silverstone and not Spa, the studio default: on this build the GT3 preset does not close
the Spa start/finish seam (|v(0) - v(end)| = 18.6% of v(0)), while Silverstone closes to 0.0%.
Showing a lap whose own solver record says it did not close would be the exact thing this
page exists to stop doing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

VEHICLE = "preset-gt3-1300kg"
TRACK = "ref-silverstone-gp"
NODES = 180


def git_sha() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=pathlib.Path, default=REPO / "frontend" / "lib" / "apexsimLandingRun.json")
    args = ap.parse_args()

    import numpy as np
    from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
    from suspensionlab.apexsim.presets import vehicle_presets
    from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
    from suspensionlab.apexsim.tire_model import reference_tires
    from suspensionlab.apexsim.track_3d import reference_tracks

    manifest = vehicle_presets()[VEHICLE]
    tires = reference_tires()
    track = reference_tracks()[TRACK]
    engine = ApexLapEngine(
        track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id],
        reference_front_kinematics(), LapConfig(),
    )
    res = engine.solve(manifest)

    stride = max(1, int(np.ceil(res.speed_profile.size / NODES)))
    idx = list(range(0, res.speed_profile.size, stride))
    s = np.asarray(res.track_s_m, float)[idx]
    v = np.asarray(res.speed_profile, float)[idx] * 3.6
    lat = np.asarray(res.lat_g, float)[idx]
    regime = [res.bottleneck_regime[i] if i < len(res.bottleneck_regime) else "POWER" for i in idx]

    # The solver's own minimum, and the sampling that used to hide it. The curve below is drawn from a
    # stride of the profile, so the slowest node it contains is not the slowest the solver found: at a
    # 180-node stride on this circuit the nodes bottom out 4.8 km/h above the true minimum. A reader who
    # takes the slowest point of the drawn curve as the car's minimum would be reading the sampling, so
    # the artifact says both numbers and which one is which.
    full_speed_kph = np.asarray(res.speed_profile, float) * 3.6
    full_s_m = np.asarray(res.track_s_m, float)
    argmin = int(np.argmin(full_speed_kph))
    payload = {
        "schema_version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "vehicle_id": manifest.vehicle_id,
        "vehicle_label": manifest.label,
        "track_id": TRACK,
        "track_label": "Silverstone GP",
        "lap_time_s": res.lap_time_s,
        "track_length_m": res.track_length_m,
        "passes_used": res.passes_used,
        "solver_converged": bool(res.solver_converged),
        "lap_completed": bool(res.lap_completed),
        "seam_gap_pct": res.seam_gap_pct,
        "confidence_tier": res.confidence_tier,
        "run_hash": res.run_hash,
        "peak_lat_g": res.peak_lat_g,
        "peak_long_g": res.peak_long_g,
        "sector_times_s": res.sector_times_s,
        "min_bumpstop_margin_m": res.min_bumpstop_margin_m,
        "min_speed_kph": round(float(full_speed_kph[argmin]), 3),
        "min_speed_s_m": round(float(full_s_m[argmin]), 1),
        "nodes_are_a_sample": True,
        "node_stride_m": round(float(s[1] - s[0]), 2) if len(s) > 1 else None,
        "nodes_note": (
            "nodes.speed_kph is the solver's profile sampled every node_stride_m; its slowest point is a "
            "sample and can be faster than the run's minimum. min_speed_kph is the solver's own minimum."
        ),
        "nodes": {
            "s_m": [round(float(x), 1) for x in s],
            "speed_kph": [round(float(x), 2) for x in v],
            "lat_g": [round(float(x), 3) for x in lat],
            "regime": regime,
        },
        "assumed_input_count": sum(
            1 for q in manifest.quantities.values() if q.provenance.value == "ASSUMED_DEFAULT"
        ),
        "measured_input_count": sum(
            1 for q in manifest.quantities.values() if q.provenance.value == "MEASURED"
        ),
    }
    args.out.write_text(json.dumps(payload, indent=1))
    print(f"wrote {args.out}  lap={res.lap_time_s:.3f}s  seam={res.seam_gap_pct:.2f}%  tier={res.confidence_tier}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
