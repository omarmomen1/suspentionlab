"""
BENCH-01 target provenance
==========================

BENCH-01 used to grade every geometry against a single 1.85 Hz ride-frequency
target attributed to "Milliken & Milliken RCVD (1995), Sec 16.2". That sentence
and the vehicle class it applies to were never verified, and the same number
was applied to a road car and to a GT3 - two classes the published band tables
put about 1.5 Hz apart.

These tests pin the replacement behaviour:
- no benchmark cites an unverified source,
- a class with no published band gets no target and no pass or fail,
- the published bands that are recorded each carry a source and a URL,
- a class that does have a published band can still be looked up.
"""

import math

import pytest

from suspensionlab.physics import ride_frequency_targets as targets
from suspensionlab.physics.kinematics import get_kinematics_benchmarks, solve_kinematics


def _gt3_hardpoints():
    from suspensionlab.backend.api.routes import kinematics_routes

    return dict(kinematics_routes.BENCHMARK_PRESETS["gt3_touring"]["hardpoints"])


@pytest.fixture(scope="module")
def benchmarks():
    hp = _gt3_hardpoints()
    sweep = solve_kinematics(hp, -30.0, 30.0, 17).to_dict()
    return {b["id"]: b for b in get_kinematics_benchmarks(hp, sweep)}


def test_no_benchmark_cites_an_unverified_book(benchmarks):
    for b in benchmarks.values():
        assert "Milliken" not in b["reference_source"], f'{b["id"]} cites Milliken'


def test_bench01_applies_no_target(benchmarks):
    b = benchmarks["BENCH-01-NAT-FREQ"]
    assert b["status"] == "NO_TARGET"
    assert b["reference_value_applied"] is None
    assert b["reference_status"] == "unverified"
    assert b["error_pct"] is None
    assert b["tolerance_pct"] is None
    # The legacy value is kept for continuity, not applied.
    assert b["reference_value"] == targets.LEGACY_TARGET_HZ


def test_bench01_says_it_is_a_motion_ratio_measurement(benchmarks):
    desc = benchmarks["BENCH-01-NAT-FREQ"]["description"].lower()
    assert "motion ratio" in desc


def test_bench01_prints_published_context_with_sources(benchmarks):
    bands = benchmarks["BENCH-01-NAT-FREQ"]["nearest_published_bands"]
    assert len(bands) >= 3
    for band in bands:
        assert band["source"], "a printed band has no source"
        assert band["source_url"].startswith("https://")
        assert band["high_hz"] is None or band["high_hz"] > band["low_hz"]


def test_bench02_does_not_claim_an_independent_reference(benchmarks):
    b = benchmarks["BENCH-02-STAT-DEFL"]
    assert b["status"] == "NO_TARGET"
    assert b["reference_status"] == "unverified"
    assert "not an independent reference" in b["reference_source"].lower()
    assert b["error_pct"] is None


def test_gt3_has_no_published_band():
    assert targets.band_for_class("gt3") is None
    assert targets.bands_for_class("gt3") == ()
    assert "gt3" in targets.CLASSES_WITH_NO_PUBLISHED_BAND


def test_road_car_bands_are_published_and_agree_on_the_ceiling():
    bands = targets.bands_for_class("road_car")
    assert len(bands) >= 2
    assert all(b.high_hz == 1.5 for b in bands)


def test_gt3_reference_is_labelled_derived_not_published():
    ref = targets.GT3_DERIVED_REFERENCE
    assert ref["kind"] == "derived"
    assert ref["wheel_rate_n_per_m"] == pytest.approx(100_000 * 0.9 ** 2)
    assert "assumption" in ref and ref["assumption"]
    # The stated value must follow from its own basis, not be typed in.
    implied = math.sqrt(ref["wheel_rate_n_per_m"] / 260.0) / (2.0 * math.pi)
    assert ref["value_hz"] == pytest.approx(implied, abs=0.05)


def test_a_class_with_a_published_band_is_graded_against_that_band():
    hp = _gt3_hardpoints()
    sweep = solve_kinematics(hp, -30.0, 30.0, 17).to_dict()
    rows = {b["id"]: b for b in get_kinematics_benchmarks(hp, sweep, vehicle_class="road_car")}
    b = rows["BENCH-01-NAT-FREQ"]
    assert b["status"] in ("PASS", "WARN", "FAIL")
    assert b["target_band"] is not None
    assert b["target_band"]["low_hz"] == 1.0 and b["target_band"]["high_hz"] == 1.5
    assert len(b["target_band"]["sources"]) == 2
    assert b["error_pct"] is not None


def test_the_same_geometry_is_not_graded_as_a_gt3():
    hp = _gt3_hardpoints()
    sweep = solve_kinematics(hp, -30.0, 30.0, 17).to_dict()
    rows = {b["id"]: b for b in get_kinematics_benchmarks(hp, sweep, vehicle_class="gt3")}
    assert rows["BENCH-01-NAT-FREQ"]["status"] == "NO_TARGET"
    assert rows["BENCH-01-NAT-FREQ"]["target_band"] is None
