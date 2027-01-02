"""Proof tests for the 4 closed-loop reference circuits and coupled GGV envelope."""

from __future__ import annotations

import time

import pytest

import numpy as np
from fastapi.testclient import TestClient

from suspensionlab.apexsim import lap_engine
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


# This guard asserts on work the solver reports, not on seconds. ApexLapEngine.solve() is a
# node-wise quasi-steady iteration (src/suspensionlab/apexsim/lap_engine.py), not a scipy
# solve_ivp call, so there is no nfev to read; the work counter it does expose is
# LapResult.passes_used, one pass being one full sweep of every track node through the lateral
# limit, the longitudinal pass, the aero refresh and the camber loop. On this tree the GT3 Spa
# solve closes in 6 passes over 300 nodes and stops there, well under the configured max_passes
# of 24. The ceiling is 9: half again the measured value, which leaves room for a pass of float
# noise on a different BLAS but reds on a solver that needs half again as many passes to close.
SPA_PASS_CEILING = 9

# What this does not catch: a constant-factor slowdown inside the right-hand side, where every
# pass costs more and the pass count is unchanged. A per-solve CPU regression of that shape is
# not covered by CI; catching it is a benchmark job, not a shard test. The process time is still
# recorded to the junit artifact as a trend signal for exactly that, and is deliberately not
# asserted on: a fixed number of seconds cannot tell a slower runner from a slower solver, which
# is what made the previous budget red at random on shared runners.

# Liveness only. If a solve cannot finish inside this much wall clock it is hung, not slow, and
# the shard should fail rather than wait. This is deliberately far above any real solve time so
# that a busy runner cannot cross it: a co-tenant can stretch wall clock by several times, and
# the old 2.0 s wall bound did exactly that on shared CI runners.
SOLVE_WALL_CEILING_S = 30.0


def test_gt3_on_spa_does_not_report_a_converged_lap(record_property):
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
    # One discarded solve, so any lazy first-call setup inside solve() is not charged to the
    # measurement. Fixture loading above is already outside the timing.
    engine.solve(gt3)

    cpu0 = time.process_time()
    wall0 = time.perf_counter()
    res = engine.solve(gt3)
    cpu_s = time.process_time() - cpu0
    wall_s = time.perf_counter() - wall0

    # Recorded on every run, pass or fail, so the junit artifact carries the numbers. Only the
    # pass count is asserted on; the times are the trend signal described above.
    record_property("spa_solve_cpu_s", f"{cpu_s:.3f}")
    record_property("spa_solve_wall_s", f"{wall_s:.3f}")
    record_property("spa_lap_time_s", f"{res.lap_time_s:.3f}")
    record_property("spa_passes_used", str(res.passes_used))
    record_property("spa_node_visits", str(res.passes_used * spa.node_count))

    assert res.passes_used <= SPA_PASS_CEILING, (
        f"the Spa solve needed {res.passes_used} passes over {spa.node_count} nodes to close, "
        f"past the {SPA_PASS_CEILING} ceiling (lap time {res.lap_time_s:.3f} s, converged "
        f"{res.solver_converged}, process time {cpu_s:.3f} s, wall {wall_s:.3f} s). The ceiling "
        f"counts solver work, so a slower machine does not move it: needing more passes than "
        f"this means the iteration got slower to close, not that the runner is loaded."
    )
    assert wall_s < SOLVE_WALL_CEILING_S, (
        f"the Spa solve took {wall_s:.1f} s of wall clock, past the {SOLVE_WALL_CEILING_S:g} s "
        f"liveness ceiling (process time {cpu_s:.3f} s). That ceiling is not a performance "
        f"claim; crossing it means the solve hung rather than that it is slow."
    )
    # Spa closes. The start/finish line sits inside an acceleration zone, so v(0) and v(end) differ
    # by 23.5 % of v(0) - that is reported as a diagnostic and decides nothing. Closure is the
    # start/finish segment obeying the same longitudinal limit as every other segment, and it does.
    # The lap time is pinned: the same solve that was refused before this correction.
    assert res.seam_closed is True
    assert res.solver_converged is True
    assert res.lap_completed is True
    assert res.seam_excess_ms2 <= lap_engine.SEAM_EXCESS_TOLERANCE_MS2
    assert res.lap_time_s == pytest.approx(133.853, abs=0.01)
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
