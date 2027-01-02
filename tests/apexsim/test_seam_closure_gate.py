"""What makes a lap closed, and why the verdict cannot be the end-speed difference.

A closed lap's speed profile is cyclic: move the start/finish line to another node and the profile
rotates with it and the lap time does not change. The engine used to decide closure on
``seam_gap_pct``, ``|v(0) - v(end)|`` as a fraction of ``v(0)``, with a 2 per cent gate. That
measurement is not a property of the solve. The start and the end of the lap are one segment apart,
so on a circuit whose line sits inside a braking or acceleration zone the two speeds differ by
design - the module docstring says so - and the fraction is taken against the slowest point of the
lap, which is exactly where such a line tends to be.

Measured on the GT3 preset at Spa, rolling the track's own node data and solving each time:

    line at node 0    lap 133.853 s   end-speed gap 6.763 m/s (23.51 %)   refused
    rolled 25         lap 133.853 s   end-speed gap 0.000 m/s ( 0.00 %)   accepted
    rolled 75         lap 133.853 s   end-speed gap 3.304 m/s ( 8.14 %)   refused
    rolled 150        lap 133.853 s   end-speed gap 1.932 m/s ( 3.06 %)   refused

One lap, four verdicts, decided by where the line sits. So the verdict was moved onto the test the
engine already computed and reported: ``seam_excess_ms2``, how far the start/finish segment exceeds
the car's longitudinal limit, which is the same limit every other segment of the lap obeys. A lap is
closed when that excess is within ``SEAM_EXCESS_TOLERANCE_MS2`` and the pass loop converged.
``seam_gap_ms`` and ``seam_gap_pct`` stay in the result as diagnostics and decide nothing.

This file used to assert the opposite, and its docstring recorded the belief that Spa genuinely does
not close. The belief was wrong, not the writing: the diagnostic it also asserted (that the
longitudinal test was silent on Spa) was the answer sitting in the same file.
"""

import copy
import sys

import numpy as np
import pytest

from suspensionlab.apexsim import lap_engine
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks


def _solve(preset_id: str, track_id: str, track=None):
    tires = reference_tires()
    manifest = vehicle_presets()[preset_id]
    engine = ApexLapEngine(
        track if track is not None else reference_tracks()[track_id],
        tires[manifest.tire_front_id],
        tires[manifest.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )
    return engine.solve(manifest)


def _rolled(track, k: int):
    """The same circuit with its start/finish line moved k nodes along."""
    rotated = copy.deepcopy(track)
    for name in (
        "kappa_horiz",
        "kappa_vert",
        "grade",
        "banking",
        "downforce",
        "az_effective",
        "cos_grade",
        "ds",
    ):
        array = getattr(rotated, name, None)
        if isinstance(array, np.ndarray) and array.shape and array.shape[0] == track.node_count:
            setattr(rotated, name, np.roll(array, k))
    return rotated


def test_spa_with_the_gt3_preset_converges():
    run = _solve("preset-gt3-1300kg", "ref-spa-francorchamps")

    assert run.seam_closed is True
    assert run.solver_converged is True
    assert run.lap_completed is True
    assert run.seam_excess_ms2 <= lap_engine.SEAM_EXCESS_TOLERANCE_MS2
    assert run.lap_time_s == pytest.approx(133.853, abs=0.01)
    assert not any("does not close" in warning for warning in run.solver_warnings)


def test_spa_with_the_fsae_preset_converges():
    run = _solve("preset-fsae-300kg", "ref-spa-francorchamps")

    assert run.seam_closed is True
    assert run.solver_converged is True
    assert run.lap_time_s == pytest.approx(168.715, abs=0.01)
    # A difference of squares over a distance can land a few ulp either side of zero; the stated
    # tolerance is what absorbs that, and this run is why it is a tolerance and not an equality.
    assert run.seam_excess_ms2 <= lap_engine.SEAM_EXCESS_TOLERANCE_MS2


def test_the_verdict_does_not_depend_on_where_the_start_finish_line_sits():
    """Roll-invariance: the same lap, the same verdict, wherever the line is.

    This is the test that would have caught the old gate. Under it, the four offsets below returned
    four different verdicts on an identical lap time.
    """
    spa = reference_tracks()["ref-spa-francorchamps"]
    baseline = _solve("preset-gt3-1300kg", "ref-spa-francorchamps", track=spa)

    for offset in (0, 25, 75, 150):
        run = _solve("preset-gt3-1300kg", "ref-spa-francorchamps", track=_rolled(spa, offset))
        assert run.solver_converged is True, (
            f"offset {offset}: the same lap was refused (end-speed gap {run.seam_gap_pct:.2f} % "
            f"of v(0), excess {run.seam_excess_ms2:.3e} m/s2)"
        )
        # 1e-6 of a 134 s lap is 1.3e-4 s: the roll reorders the arithmetic, so the times agree to
        # about 2e-8 relative here and a tighter bound would be testing float ordering, not physics.
        assert run.lap_time_s == pytest.approx(baseline.lap_time_s, rel=1e-6), (
            f"offset {offset}: the lap time moved with the start/finish line, so the profile is "
            f"not cyclic"
        )


def test_the_end_speed_difference_is_reported_and_decides_nothing():
    """Spa's line sits in an acceleration zone, so the gap is large while the lap is closed."""
    run = _solve("preset-gt3-1300kg", "ref-spa-francorchamps")

    assert run.seam_gap_ms == pytest.approx(
        abs(float(run.speed_profile[0]) - float(run.speed_profile[-1])), abs=1e-9
    )
    assert run.seam_gap_pct == pytest.approx(
        100.0 * run.seam_gap_ms / float(run.speed_profile[0]), abs=1e-9
    )
    # Larger than the band the old gate used, and the lap is still closed.
    assert run.seam_gap_pct > lap_engine.SEAM_CLOSURE_LIMIT_PCT
    assert run.solver_converged is True


def test_the_reference_circuit_still_converges():
    """The anti-over-tightening guard: a track that closes keeps its verdict."""
    run = _solve("preset-gt3-1300kg", "ref-elevation-circuit")

    assert run.seam_closed is True
    assert run.solver_converged is True
    assert run.lap_completed is True


def test_the_verdict_rests_on_the_longitudinal_excess(monkeypatch):
    """The mechanism, not the number: move the excess tolerance and the verdict moves with it.

    Nothing about the solve changes here - the same profile is judged against a tolerance that no
    seam can meet. If the verdict still came back converged, it would be deciding on something else.
    """
    monkeypatch.setattr(lap_engine, "SEAM_EXCESS_TOLERANCE_MS2", -1.0)

    run = _solve("preset-gt3-1300kg", "ref-spa-francorchamps")

    assert run.seam_closed is False
    assert run.solver_converged is False
    assert run.lap_completed is False
    assert any("does not close" in warning for warning in run.solver_warnings)
