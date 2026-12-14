"""A lap that does not close its start/finish seam must not report converged.

The pass loop stops when v(0) stops moving between passes, not when v(end) meets it. Spa with the GT3
preset therefore reported solver_converged True and lap_completed True while its start and end speeds
differed by 6.655 m/s, 18.634 % of v(0). The studio opens on Spa with the GT3 preset selected, so a
first run with no clicks reported a converged lap that was not cyclic.

The gate is a fraction of v(0) (lap_engine.SEAM_CLOSURE_LIMIT_PCT), stated in the engine with the measured basis
for the number and pinned here, so it cannot be widened to make a track pass.
"""

import sys

import pytest

from suspensionlab.apexsim import lap_engine
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks


def _solve(preset_id: str, track_id: str):
    tires = reference_tires()
    manifest = vehicle_presets()[preset_id]
    engine = ApexLapEngine(
        reference_tracks()[track_id],
        tires[manifest.tire_front_id],
        tires[manifest.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )
    return engine.solve(manifest)


def test_spa_with_the_gt3_preset_does_not_report_converged():
    run = _solve("preset-gt3-1300kg", "ref-spa-francorchamps")

    assert run.solver_converged is False, "a lap whose ends differ by 6.66 m/s reported converged"
    assert run.seam_closed is False
    assert run.lap_completed is False
    # The gap is the run's own start and end speed, not a recorded figure: the assertion says the
    # report agrees with the profile it came from, and the magnitude is then read off that profile.
    expected_gap_ms = abs(float(run.speed_profile[0]) - float(run.speed_profile[-1]))
    assert run.seam_gap_ms == pytest.approx(expected_gap_ms, abs=1e-9)
    assert run.seam_gap_pct == pytest.approx(
        100.0 * expected_gap_ms / float(run.speed_profile[0]), abs=1e-9
    )
    assert run.seam_gap_pct > lap_engine.SEAM_CLOSURE_LIMIT_PCT
    assert any("does not close" in warning for warning in run.solver_warnings)


def test_spa_with_the_fsae_preset_does_not_report_converged():
    run = _solve("preset-fsae-300kg", "ref-spa-francorchamps")

    assert run.solver_converged is False, "a lap whose ends differ by 4.11 m/s reported converged"
    assert run.seam_closed is False
    expected_gap_ms = abs(float(run.speed_profile[0]) - float(run.speed_profile[-1]))
    assert run.seam_gap_ms == pytest.approx(expected_gap_ms, abs=1e-9)


def test_the_reference_circuit_still_converges():
    """The anti-over-tightening guard: a track that closes must keep its verdict."""
    run = _solve("preset-gt3-1300kg", "ref-elevation-circuit")

    assert run.seam_closed is True
    assert run.solver_converged is True
    assert run.lap_completed is True


def test_the_closure_limit_separates_the_two_groups():
    """The limit is pinned by where it sits between the two groups, not by its own literal.

    A widening that lets Spa through fails the lower bound; a tightening that refuses the reference
    circuit fails the upper one. Both bounds are the runs' own measured gaps, so the constant cannot
    move without a lap moving with it.
    """
    closing = [_solve("preset-gt3-1300kg", "ref-elevation-circuit").seam_gap_pct,
               _solve("preset-fsae-300kg", "ref-elevation-circuit").seam_gap_pct]
    open_seams = [_solve("preset-gt3-1300kg", "ref-spa-francorchamps").seam_gap_pct,
                  _solve("preset-fsae-300kg", "ref-spa-francorchamps").seam_gap_pct]

    assert max(closing) < lap_engine.SEAM_CLOSURE_LIMIT_PCT < min(open_seams)


def test_the_longitudinal_seam_diagnostic_is_silent_on_an_open_seam():
    """seam_excess_ms2 answers a different question and is 0.0 on a lap that does not close.

    It asks whether the last segment can absorb the speed difference within the car's longitudinal
    limit; at 23.42 m of spacing that takes a gap far larger than 6.66 m/s to trip. The closure gate
    is the check that fires, and this test records why the other one cannot be relied on.
    """
    run = _solve("preset-gt3-1300kg", "ref-spa-francorchamps")

    # The identity check first, because None is also falsy and a missing field must not pass as a
    # silent diagnostic.
    assert run.seam_excess_ms2 is not None
    # max(0.0, |a_needed| - cap) is a difference of two sums of order 10 m/s2, so on a segment that
    # absorbs the gap it lands on rounding dust rather than on an exact zero: 1.8e-15 m/s2 was
    # measured on an engine whose arithmetic changed while the seam did not. Asserting falsiness
    # makes that dust a red build nobody can act on, and it says nothing about the seam. The floor
    # is 64 ulps of the terms being subtracted, which is the most rounding that subtraction can
    # produce; a real excess sits orders of magnitude above it, because tripping this diagnostic
    # needs a gap far larger than the 6.66 m/s Spa leaves open.
    floor = 64.0 * sys.float_info.epsilon * abs(run.peak_long_g) * LapConfig().gravity
    assert run.seam_excess_ms2 <= floor, (
        f"the longitudinal diagnostic reported {run.seam_excess_ms2:.3e} m/s2 on an open seam, "
        f"above the {floor:.3e} m/s2 rounding floor"
    )
    # The point of the test: a silent diagnostic is not a closed seam. The gate is what fires.
    assert run.seam_closed is False
