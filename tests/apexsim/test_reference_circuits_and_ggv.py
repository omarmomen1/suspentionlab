"""Proof tests for the 4 closed-loop reference circuits and coupled GGV envelope."""

from __future__ import annotations

import time

import numpy as np
from fastapi.testclient import TestClient

from suspensionlab.apexsim.lap_engine import ApexLapEngine
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks
from suspensionlab.apexsim.truth_registry import Provenance
from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier


def _segments_intersect(x: np.ndarray, y: np.ndarray) -> bool:
    n = int(x.size)

    def ccw(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> bool:
        return (cy - ay) * (bx - ax) > (by - ay) * (cx - ax)

    def hits(p1, p2, p3, p4) -> bool:
        return (ccw(*p1, *p3, *p4) != ccw(*p2, *p3, *p4)) and (
            ccw(*p1, *p2, *p3) != ccw(*p1, *p2, *p4)
        )

    for i in range(n):
        p1 = (float(x[i]), float(y[i]))
        p2 = (float(x[(i + 1) % n]), float(y[(i + 1) % n]))
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            p3 = (float(x[j]), float(y[j]))
            p4 = (float(x[(j + 1) % n]), float(y[(j + 1) % n]))
            if hits(p1, p2, p3, p4):
                return True
    return False


def test_reference_circuits_are_closed_monotonic_and_non_intersecting():
    tracks = reference_tracks()
    new_ids = (
        "ref-spa-francorchamps",
        "ref-silverstone-gp",
        "ref-monza-gp",
        "ref-fsae-endurance",
    )
    for tid in new_ids:
        track = tracks[tid]
        assert track.closed is True
        assert track.provenance == Provenance.PUBLISHED_REF
        assert track.survey_status == "REFERENCE_LAYOUT_NOT_LIDAR"
        assert np.all(np.diff(track.s) > 0.0)
        assert not _segments_intersect(track.x, track.y), f"{tid} has a self-intersection"
        assert track.corner_labels
        assert len(track.sector_splits) >= 3


def test_gt3_on_spa_converges_under_two_seconds_with_realistic_lap_time():
    tracks = reference_tracks()
    tires = reference_tires()
    gt3 = vehicle_presets()["preset-gt3-1300kg"]
    spa = tracks["ref-spa-francorchamps"]

    engine = ApexLapEngine(
        spa,
        tires[gt3.tire_front_id],
        tires[gt3.tire_rear_id],
        reference_front_kinematics(),
    )
    t0 = time.perf_counter()
    res = engine.solve(gt3)
    elapsed = time.perf_counter() - t0

    assert elapsed < 2.0
    assert res.solver_converged is True
    assert res.lap_completed is True
    assert res.lap_time_s is not None
    assert 125.0 <= res.lap_time_s <= 155.0
    assert res.min_ground_clearance_m > 0.010
    assert res.min_bumpstop_margin_m > 0.0


def test_ggv_envelope_lateral_grip_increases_with_speed_and_sim_route_returns_it():
    tracks = reference_tracks()
    tires = reference_tires()
    gt3 = vehicle_presets()["preset-gt3-1300kg"]
    spa = tracks["ref-spa-francorchamps"]
    engine = ApexLapEngine(
        spa,
        tires[gt3.tire_front_id],
        tires[gt3.tire_rear_id],
        reference_front_kinematics(),
    )
    ggv = engine.compute_ggv_envelope(gt3)
    assert len(ggv["speed_ms"]) == 7
    assert all(
        ggv["max_lat_g"][i] < ggv["max_lat_g"][i + 1]
        for i in range(len(ggv["max_lat_g"]) - 1)
    )

    user = UserContext(
        user_id="00000000-0000-0000-0000-000000000000",
        plan=PlanTier.ENTERPRISE.value,
        email="engineer@suspensionlab.com",
        name="Test Engineer",
        onboarding_complete=True,
        is_admin=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v2/apexsim/simulate",
                json={
                    "vehicle": {"preset_id": "preset-gt3-1300kg"},
                    "track": {"preset_id": "ref-spa-francorchamps"},
                },
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["ggv_envelope"]["speed_ms"]
            assert body["track"]["survey_status"] == "REFERENCE_LAYOUT_NOT_LIDAR"
            assert len(body["track"]["x_m"]) == len(body["run"]["nodes"]["speed_ms"])
            assert body["run"]["nodes"]["bottleneck_regime"]
    finally:
        app.dependency_overrides.pop(verify_api_key, None)
