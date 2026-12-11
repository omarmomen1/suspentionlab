"""batch-optimize must not hide a corner solution or a truncated candidate list."""
from suspensionlab.backend.services.experiment_service import ExperimentService

BASE = {"m_s": 320, "m_u": 45, "k_t": 220000, "MR": 0.85}


def _run(ks, c):
    return ExperimentService.batch_optimize_pareto(
        base_params=BASE,
        param_ranges={"k_s": ks, "c": c},
        road_profile={"speed_mps": 30},
    )


def test_corner_warnings_are_in_the_response_and_match_the_bounds():
    res = _run([15000, 55000, 4], [900, 3900, 4])
    assert "corner_warnings" in res
    pinned = [w for w in res["corner_warnings"] if "LOWER" in w or "UPPER" in w]
    assert pinned, "default-style sweep pins a bound; the response must say so"
    # Independent check from the shipped points: a frontier point on a bound exists.
    bounds = {"k_s": (15000.0, 55000.0), "c": (900.0, 3900.0)}
    on_edge = any(
        abs(pt["params"][k] - lo) < 1e-6 or abs(pt["params"][k] - hi) < 1e-6
        for pt in res["pareto_frontier"] for k, (lo, hi) in bounds.items()
    )
    assert on_edge


def test_small_grid_is_not_marked_truncated():
    ks, c = [15000, 55000, 3], [900, 3900, 3]
    res = _run(ks, c)
    # Every point of the grid the request asked for, so the count follows the ranges.
    assert res["total_evaluated"] == ks[2] * c[2]
    assert res["candidates_truncated"] is False
    assert res["candidates_note"] is None
    assert res["candidates_shipped"] == len(res["candidates"]) == res["feasible_count"]


def test_grid_over_50_points_says_it_was_truncated():
    ks, c = [15000, 55000, 8], [900, 3900, 8]
    res = _run(ks, c)  # 64 points, cap is 50
    assert res["total_evaluated"] == ks[2] * c[2]
    assert res["candidates_shipped"] == len(res["candidates"]) == 50
    assert res["feasible_count"] > res["candidates_shipped"]
    assert res["candidates_truncated"] is True
    assert "50 of" in res["candidates_note"]


def test_service_layer_warnings_match_the_optimizers_own_rule():
    from suspensionlab.physics.pareto_optimizer import (
        OptimizationObjective, SuspensionParetoOptimizer, quarter_car_feasibility_constraints,
    )
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile

    res = _run([15000, 55000, 4], [900, 3900, 4])
    f = SuspensionParetoOptimizer().optimize(
        QuarterCarParams(m_s=320.0, m_u=45.0, k_s=35000.0, c=2200.0, k_t=220000.0, MR=0.85),
        RoadProfile(profile_type="iso8608", iso_class="B", amplitude=0.02, frequency=2.0,
                    duration=1.0, speed_mps=30.0),
        [OptimizationObjective("rms_body_accel", minimize=True, unit="m/s2"),
         OptimizationObjective("tire_load_variation", minimize=True, unit="N")],
        quarter_car_feasibility_constraints(),
        {"k_s": (15000.0, 55000.0, 4), "c": (900.0, 3900.0, 4)},
    )
    assert res["corner_warnings"] == f.corner_warnings()


def test_interior_only_frontier_gives_no_corner_warning():
    from suspensionlab.backend.services.experiment_service import _grid_corner_warnings

    rows = [{"params": {"k_s": 30000.0, "c": 2000.0}}]
    assert _grid_corner_warnings(rows, {"k_s": (15000.0, 55000.0, 6), "c": (900.0, 3900.0, 6)}) == []


def test_batch_optimize_echoes_the_road_profile_it_used():
    """The response has to say which road its numbers belong to.

    The page sends only a speed, so the class comes from the service default. Before this the
    response carried no road at all and the panel had nothing truthful to show.
    """
    from suspensionlab.backend.services.experiment_service import ExperimentService

    base = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 220000.0, "MR": 0.85}
    ranges = {"k_s": [30000.0, 40000.0, 3], "c": [1800.0, 2600.0, 3]}

    default_run = ExperimentService.batch_optimize_pareto(
        base_params=dict(base), param_ranges=dict(ranges), road_profile={"speed_mps": 30.0}
    )
    road = default_run["road_profile"]
    assert road["profile_type"] == "iso8608"
    assert road["iso_class"] == "B", road
    assert road["speed_mps"] == 30.0
    assert road["duration"] == 1.0

    class_a = ExperimentService.batch_optimize_pareto(
        base_params=dict(base), param_ranges=dict(ranges), road_profile={"speed_mps": 30.0, "iso_class": "A"}
    )
    assert class_a["road_profile"]["iso_class"] == "A"
    # A smoother road must read quieter than the default class B on the same car.
    assert class_a["reference"]["rms_body_accel"] < default_run["reference"]["rms_body_accel"]
