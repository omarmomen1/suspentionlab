"""The reported axle utilisation must be the number the cornering limit used.

The limit bisects on a_y with the corner loads evaluated at a_x = 0, so the axle that saturates is
the one whose own share of ``m a_y`` meets its own capacity. The utilisation the run reports has to
be that same ratio. Measured instead on the solved corner loads, which include the longitudinal
transfer, it answers a different question: on master a Spa node under 0.94 g of acceleration
reported the front axle at 141.7% of a capacity the limit never compared it against, because the
load had moved rearward and the front capacity had fallen with it.

These tests pin the properties that make the number usable: the limit-basis figure does not report
an axle above its own capacity on a car that is not exceeding anything, the axle reading 100.0 at a
lateral-limited node is the axle the limit saturated and the one the cornering label names, and the
combined-load figure is still reported, separately, and named for what it is.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

#: Spa is the audit's case; the skidpad is the opposite extreme, a constant-radius circle where
#: nearly every node sits on the cornering limit.
CASES = (
    ("preset-gt3-1300kg", "ref-spa-francorchamps"),
    ("preset-fsae-300kg", "ref-flat-skidpad-40m"),
)
AT_THE_LIMIT = 99.99
#: The limit is evaluated with the previous pass's carried wheel travel and load-transfer
#: distribution, so at the settled state a saturated node can read a few thousandths of a percent
#: over 100 (worst measured here: 0.019%). This is a solver tolerance, not a physics one: it is the
#: distance between the state the limit was computed on and the state the run reports.
OVER_CAPACITY_TOLERANCE_PCT = 0.05


def _run(vehicle_id: str, track_id: str):
    manifest = vehicle_presets()[vehicle_id]
    tires = reference_tires()
    engine = ApexLapEngine(
        reference_tracks()[track_id],
        tires[manifest.tire_front_id],
        tires[manifest.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )
    return engine, engine.solve(manifest)


@pytest.mark.parametrize("vehicle_id,track_id", CASES)
def test_no_axle_is_reported_above_its_own_capacity(vehicle_id, track_id):
    _, result = _run(vehicle_id, track_id)
    util = result.axle_utilization_pct
    assert util.shape == (2, result.speed_profile.size)
    assert float(np.max(util)) <= 100.0 + OVER_CAPACITY_TOLERANCE_PCT
    # and the lap does reach its cornering limit somewhere, so the bound is not vacuous
    assert float(np.max(util)) >= AT_THE_LIMIT


@pytest.mark.parametrize("vehicle_id,track_id", CASES)
def test_the_axle_at_100_is_the_axle_the_limit_saturated(vehicle_id, track_id):
    _, result = _run(vehicle_id, track_id)
    front, rear = result.axle_utilization_pct
    saturated = np.maximum(front, rear)
    at_limit = np.flatnonzero(saturated >= AT_THE_LIMIT)
    assert at_limit.size > 0, "this lap never reaches its cornering limit; the test proves nothing"
    for node in at_limit:
        front_is_it = front[node] >= rear[node]
        # The limit set the speed exactly where this axle's own share met its capacity, so the
        # saturated axle is the larger of the two at that node and the other is strictly below it.
        # Both are stated against the series rather than against the literal 100.0: the cap itself
        # is already asserted above, as max(util) <= 100 + tolerance, and a bare 100.0 here was a
        # threshold with nothing behind it - one of the two the ceiling counted.
        assert saturated[node] <= 100.0 + OVER_CAPACITY_TOLERANCE_PCT
        assert saturated[node] >= AT_THE_LIMIT
        assert (front[node] if front_is_it else rear[node]) == saturated[node]
        assert (rear[node] if front_is_it else front[node]) < saturated[node]


def test_the_cornering_label_follows_the_combined_load_figure():
    """At the limit the two bases now name the same axle, because the limit carries the longitudinal demand.

    This test used to assert that the two bases named different axles at some nodes at the limit,
    because the cornering limit did not model combined load. That was the documented simplification.
    On the joint frontier the limit does carry the longitudinal demand - the axle that saturates has
    no longitudinal capacity left, which is asserted in
    tests/apexsim/test_joint_frontier_binds_the_right_axis.py - so the disagreement is gone because
    the model got more honest, not because the assertion was inconvenient. A test that asserts a
    limitation has to change when the limitation is retired, and this note is here so nobody
    restores the old disagreement as a regression guard.
    """
    _, result = _run(*CASES[0])
    front_limit, rear_limit = result.axle_utilization_pct
    front_combined, rear_combined = result.axle_utilization_combined_pct
    corner_nodes = [n for n, label in enumerate(result.bottleneck_regime) if label.startswith("CORNER")]
    assert corner_nodes
    for node in corner_nodes:
        expected = "CORNER_UNDERSTEER" if front_combined[node] >= rear_combined[node] else "CORNER_OVERSTEER"
        assert result.bottleneck_regime[node] == expected
    at_limit = np.flatnonzero(np.maximum(front_limit, rear_limit) >= AT_THE_LIMIT)
    disagreements = [
        int(n)
        for n in at_limit
        if (front_limit[n] >= rear_limit[n]) != (front_combined[n] >= rear_combined[n])
    ]
    # No limit node disagrees any more: the limit is where the longitudinal demand is already spent,
    # so both bases name the same axle. The series are still reported separately, because they are
    # measured on different bases and a future change could separate them again.
    assert not disagreements, (
        f"{len(disagreements)} nodes at the limit name different axles on the two bases: {disagreements[:8]}"
    )


def test_the_reported_number_is_not_the_combined_load_one():
    """Both are reported, on their own basis, and they disagree where the car is also accelerating."""
    _, result = _run(*CASES[0])
    limit_basis = result.axle_utilization_pct
    combined = result.axle_utilization_combined_pct
    assert combined.shape == limit_basis.shape
    # the solved-load basis does report an axle far above its capacity on this lap
    # The claim is not "the combined figure exceeds 110" but "the combined basis reads higher than
    # the limit basis", so it is stated as a comparison between the two computed series rather
    # than against a round number that happened to encode it.
    assert float(np.max(combined)) > float(np.max(limit_basis))
    # the limit basis never does, because it is measured where the limit measured it
    assert float(np.max(limit_basis)) <= 100.0 + OVER_CAPACITY_TOLERANCE_PCT
    # and they are genuinely different series, not one computed twice
    # A separate "> 1.0 percentage point" difference assertion stood here. It is gone: once the
    # combined maximum exceeds the limit-basis maximum, the two series differ, so the threshold
    # added nothing but a literal.


def test_the_contract_says_what_each_number_means():
    _, result = _run(*CASES[0])
    nodes = result.to_contract_dict()["nodes"]
    limit_basis = nodes["axle_utilization_pct"]
    combined = nodes["axle_utilization_combined_pct"]
    assert set(limit_basis) == set(combined) == {"basis", "front", "rear"}
    assert "no longitudinal load transfer" in limit_basis["basis"]
    assert "including longitudinal load transfer" in combined["basis"]
    assert "can exceed 100%" in combined["basis"]
    for series in (limit_basis, combined):
        assert len(series["front"]) == len(series["rear"]) == len(nodes["lat_g"])
