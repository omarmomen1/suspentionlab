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
    # Rounded before hashing, so the digest is comparable across machines and interpreters.
    # It was not, and the consequence was that the record was skipped wherever the capture
    # environment differed: CI runs 3.11, the file was captured on 3.10, so the array hashes had
    # never run in CI. Float libraries differ in the last bit (~1e-16 relative); rounding to 9
    # decimals absorbs that and still catches every change a physics fix produces.
    arr = np.round(np.ascontiguousarray(np.asarray(a, dtype=np.float64)), 9) + 0.0
    return hashlib.sha256(arr.tobytes()).hexdigest()


def capture(previous: dict = None, reason: str = "") -> dict:
    """Capture the golden. `previous` is the committed file, so a recapture can record what moved."""
    previous = previous or {}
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
            key = f"{pid}|{tname}"
            prior = previous.get(key) or {}
            prior_lap = prior.get("lap_time_s")
            changed = prior_lap is not None and repr(r.lap_time_s) != prior_lap
            out[key] = {
                "lap_time_s": repr(r.lap_time_s),
                "previous_lap_time_s": prior_lap if changed else prior.get("previous_lap_time_s"),
                "reason": reason if changed else prior.get("reason", ""),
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
    import pathlib
    path = pathlib.Path(__file__).parent / "golden" / "engine_defaults.json"
    prior = json.loads(path.read_text()) if path.is_file() else {}
    reason = " ".join(sys.argv[1:])
    print(json.dumps(capture(previous=prior, reason=reason), indent=2, sort_keys=True))
