"""The landing artifact must carry the solver's minimum, not the slowest point of a sample.

The artifact ships a drawn curve built from a stride of the solver's speed profile, and its slowest node
is not the slowest the solver found: at the stride the export used, the nodes bottom out about 4.8 km/h
above the true minimum on Silverstone. A reader taking the lowest point of the drawn curve as the car's
minimum would be reading the sampling.

So the artifact carries both, says which is which, and this test holds it to that: the reported minimum
matches a fresh solve of the same preset and track, the sampled nodes can never be slower than it, and
the sampling is stated in the file rather than left for a reader to infer.
"""
import json
import pathlib

import numpy as np
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

RUN = json.loads((pathlib.Path(__file__).resolve().parents[2] / "frontend" / "lib" / "apexsimLandingRun.json").read_text())


def _solve():
    manifest = vehicle_presets()[RUN["vehicle_id"]]
    tires = reference_tires()
    track = reference_tracks()[RUN["track_id"]]
    engine = ApexLapEngine(
        track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id],
        reference_front_kinematics(), LapConfig(),
    )
    return engine.solve(manifest)


def test_the_artifact_reports_the_solvers_own_minimum():
    result = _solve()
    solved_min = float(np.min(np.asarray(result.speed_profile, float))) * 3.6
    assert "min_speed_kph" in RUN, "the artifact must carry the solver's minimum, not only a sampled curve"
    assert RUN["min_speed_kph"] == pytest.approx(solved_min, rel=1e-3), (
        f"artifact reports {RUN['min_speed_kph']} km/h, a fresh solve of the same preset and track gives {solved_min}"
    )
    assert RUN["min_speed_s_m"] == pytest.approx(float(result.track_s_m[int(np.argmin(result.speed_profile))]), abs=1.0)


def test_the_sampled_curve_cannot_be_slower_than_the_solver():
    slowest_node = min(RUN["nodes"]["speed_kph"])
    assert slowest_node >= RUN["min_speed_kph"], (
        "a sample of the profile cannot contain a point slower than the profile's own minimum"
    )
    print(f"\nsampled slowest node {slowest_node:.2f} km/h, solver minimum {RUN['min_speed_kph']:.2f} km/h, "
          f"stride {RUN.get('node_stride_m')} m")


def test_the_artifact_says_its_curve_is_a_sample():
    assert RUN.get("nodes_are_a_sample") is True
    assert isinstance(RUN.get("node_stride_m"), (int, float)) and RUN["node_stride_m"] > 0
    note = RUN.get("nodes_note", "")
    assert "sample" in note.lower() and "stride" in note.lower(), (
        "the artifact must say in its own record that nodes.speed_kph is a sample of the profile"
    )
