"""Capture exact lap-engine outputs for the reference presets x tracks.

Run `python tests/apexsim/golden_capture.py` to print JSON. The committed file
tests/apexsim/golden/engine_defaults.json was captured BEFORE the aero-map change
(wave 27); the golden test requires bit-identical output afterwards.
"""
import hashlib
import json
import platform
import sys

import numpy as np

sys.path.insert(0, "src")

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim import run_fingerprint
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import elevation_circuit, flat_skidpad


def _h(a) -> str:
    return hashlib.sha256(np.ascontiguousarray(np.asarray(a, dtype=np.float64)).tobytes()).hexdigest()


def capture() -> dict:
    tires = reference_tires()
    rack = reference_front_kinematics()
    out = {"_env": {"machine": platform.machine(), "numpy": np.__version__.split(".")[0] + "." + np.__version__.split(".")[1], "python": platform.python_version_tuple()[0] + "." + platform.python_version_tuple()[1]}}
    for pid, manifest in sorted(vehicle_presets().items()):
        for tname, track in (("skidpad", flat_skidpad()), ("circuit", elevation_circuit())):
            engine = ApexLapEngine(track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id], rack, LapConfig())
            try:
                r = engine.solve(manifest)
            except Exception as exc:  # a refusal is also a golden outcome
                out[f"{pid}|{tname}"] = {"error": type(exc).__name__, "message": str(exc)[:200]}
                continue
            out[f"{pid}|{tname}"] = {
                "lap_time_s": repr(r.lap_time_s),
                "run_hash": r.run_hash,
                "manifest_run_hash": manifest.run_hash(),
                # Recorded so a captured lap names the track and the engine that produced it, not
                # only the car. Absent from records captured before the run fingerprint existed.
                "track_name": track.name,
                "track_node_count": int(track.node_count),
                "solver_version": str(run_fingerprint._package_version()),
                "solver_revision": int(run_fingerprint.SOLVER_REVISION),
                "passes_used": r.passes_used,
                "seam_speed_change_ms": repr(r.seam_speed_change_ms),
                "seam_gap_ms": repr(r.seam_gap_ms),
                "seam_excess_ms2": repr(r.seam_excess_ms2),
                "speed_profile_sha256": _h(r.speed_profile),
                "corner_loads_sha256": _h(r.corner_loads),
                "ride_heights_sha256": _h(r.ride_heights),
                "sector_times_sha256": _h(r.sector_times_s),
                "aero_balance_front": repr(r.aero_balance_front),
            }
    return out


if __name__ == "__main__":
    print(json.dumps(capture(), indent=2, sort_keys=True))
