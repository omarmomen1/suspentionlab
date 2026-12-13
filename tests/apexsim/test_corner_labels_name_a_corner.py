"""Every corner label that prints sits on a corner the run actually has.

The reference tracks place their labels at declared lap fractions rather than at positions derived from
the geometry, so a label can land where the car is not slowing at all. Measured on the GT3 preset before
the filter: Spa's "La Source" label sat where the model was doing 180.8 km/h, and "Les Combes" at 278.2,
against real corners taken at about 44 and about 110.

This test re-derives the condition itself rather than trusting the filter, so a filter that lets a label
through is caught here: for each reference track, every label that survives must have a local minimum of
the run's own speed profile within the stated window of it, below the stated speed. Labels that fail are
reported by name so the next reader can see which claims were withdrawn and where they sat.
"""
import numpy as np
import pytest

from suspensionlab.apexsim.corner_labels import (
    LABEL_CONTEXT_M,
    LABEL_DIP_FRACTION,
    LABEL_WINDOW_M,
    labels_the_run_supports,
)
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

TRACKS = ["ref-spa-francorchamps", "ref-silverstone-gp", "ref-monza-gp"]


def _solve(track_id):
    manifest = vehicle_presets()["preset-gt3-1300kg"]
    tires = reference_tires()
    track = reference_tracks()[track_id]
    engine = ApexLapEngine(
        track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id],
        reference_front_kinematics(), LapConfig(),
    )
    return track, engine.solve(manifest)


def _dip_at(speed_kph, s_m, label_s, window_m=LABEL_WINDOW_M, context_m=LABEL_CONTEXT_M):
    """The deepest dip within the window, as a fraction of the local fastest point.

    Derived here rather than by the module, so a filter that lets a label through is caught.
    """
    v = np.asarray(speed_kph, dtype=float)
    s = np.asarray(s_m, dtype=float)
    idx = [i for i in range(v.size) if v[i] <= v[i - 1] and v[i] <= v[(i + 1) % v.size]]
    near = [i for i in idx if abs(s[i] - label_s) <= window_m]
    context = np.abs(s - label_s) <= context_m
    if not near or not context.any():
        return None
    fastest = float(v[context].max())
    return 0.0 if fastest <= 0.0 else (fastest - min(v[i] for i in near)) / fastest


@pytest.mark.parametrize("track_id", TRACKS)
def test_every_printed_corner_label_sits_on_a_corner_the_run_has(track_id):
    track, result = _solve(track_id)
    speed_kph = np.asarray(result.speed_profile, dtype=float) * 3.6
    kept, dropped = labels_the_run_supports(track.corner_labels, result.track_s_m, result.speed_profile)

    for label in kept:
        dip = _dip_at(speed_kph, result.track_s_m, float(label["s_m"]))
        assert dip is not None and dip >= LABEL_DIP_FRACTION, (
            f"{track_id}: label {label.get('label')} ({label.get('name')}) at {float(label['s_m']):.0f} m "
            f"printed, but the deepest dip within {LABEL_WINDOW_M:.0f} m is {dip}, under the "
            f"{LABEL_DIP_FRACTION} a named corner has to dip by"
        )

    for label in dropped:
        dip = _dip_at(speed_kph, result.track_s_m, float(label["s_m"]))
        assert dip is None or dip < LABEL_DIP_FRACTION, (
            f"{track_id}: label {label.get('label')} ({label.get('name')}) was dropped, but the run dips "
            f"{dip:.3f} within {LABEL_WINDOW_M:.0f} m of it - the filter is too strict there"
        )

    # The band has to stay empty: a label prints exactly when it dips at least the threshold, so no value
    # lies between the deepest withdrawn label and the shallowest printed one. If a future change moves a
    # corner into that band, this says so instead of the label quietly disappearing.
    printed_dips = [d for d in (_dip_at(speed_kph, result.track_s_m, float(l["s_m"])) for l in kept) if d is not None]
    withdrawn_dips = [d for d in (_dip_at(speed_kph, result.track_s_m, float(l["s_m"])) for l in dropped) if d is not None]
    if printed_dips and withdrawn_dips:
        assert min(printed_dips) >= LABEL_DIP_FRACTION > max(withdrawn_dips), (
            f"{track_id}: the band is not empty - shallowest printed dip {min(printed_dips):.3f}, "
            f"deepest withdrawn {max(withdrawn_dips):.3f}, threshold {LABEL_DIP_FRACTION}"
        )

    print(
        f"\n{track_id}: {len(kept)} label(s) printed, {len(dropped)} withdrawn"
        + (": " + ", ".join(f"{d.get('label')} at {float(d['s_m']):.0f} m" for d in dropped) if dropped else "")
    )


def test_the_spa_labels_that_printed_before_this_filter_do_not_print_now():
    """The measured case, pinned as a behaviour rather than as a list of names."""
    track, result = _solve("ref-spa-francorchamps")
    speed_kph = np.asarray(result.speed_profile, dtype=float) * 3.6
    kept, dropped = labels_the_run_supports(track.corner_labels, result.track_s_m, result.speed_profile)
    assert track.corner_labels, "the Spa track must carry labels for this test to mean anything"
    assert dropped, "no Spa label was withdrawn, so the filter is not doing anything on the circuit that motivated it"
    assert len(kept) + len(dropped) == len(track.corner_labels)
    for label in kept:
        dip = _dip_at(speed_kph, result.track_s_m, float(label["s_m"]))
        assert dip is not None and dip >= LABEL_DIP_FRACTION
