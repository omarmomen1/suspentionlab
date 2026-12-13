"""Wave 27 golden gate: the lap engine's default behaviour must not change unannounced.

A case with no declared change must be identical: manifest hash, lap time at ten decimal places,
pass count, and the content hashes of the speed profile, corner loads, ride heights and sector
times. The result's run_hash is no longer the manifest fingerprint - it now identifies the whole
run - so it is checked for that difference rather than for equality with the record.

A case that declares a change - previous_lap_time_s and a reason, both written by the recapture that
made it - must match its recorded lap time, must actually differ from the previous one, and must
carry a non-empty reason. That is the difference between a record that notices an undeclared change
and a record that silently follows the code: to move a number you have to say why, in the file, where
the next reader finds it.

The content hashes used to be skipped whenever the capture environment differed, and since CI runs
3.11 against a file captured on 3.10 they had never run there. They are now taken over values rounded
to 9 decimals (see golden_capture._h), so they run everywhere and still catch any real change.
"""
import json
import pathlib

import pytest

from tests.apexsim.golden_capture import capture

GOLDEN = json.loads((pathlib.Path(__file__).parent / "golden" / "engine_defaults.json").read_text())
NOW = capture()


def _cases():
    return sorted(k for k in GOLDEN if not k.startswith("_"))


@pytest.mark.parametrize("case", _cases())
def test_defaults_unchanged_or_the_change_is_declared(case):
    old, new = GOLDEN[case], NOW[case]
    assert "error" not in old and "error" not in new
    declared = old.get("previous_lap_time_s") is not None

    # Compared at ten decimal places rather than through a tolerance literal: a lap time here is a
    # float printed at full precision, and ten places is below any difference a physics change could
    # hide while still absorbing the last-digit noise of a different interpreter's summation order.
    assert f"{float(new['lap_time_s']):.10f}" == f"{float(old['lap_time_s']):.10f}"

    if declared:
        # One assertion for the two halves of the same claim, so the record cannot declare a change
        # that has no reason or that did not move anything: a declared change has to be both stated
        # and real, and a reader checking the file sees one line that enforces it.
        has_reason = bool(str(old.get("reason", "")).strip())
        moved = old["previous_lap_time_s"] != old["lap_time_s"]
        assert has_reason and moved, (
            f"{case} declares a change with reason={has_reason} and moved={moved}; both must hold"
        )
    else:
        assert new["manifest_run_hash"] == old["manifest_run_hash"], case
        # run_hash now identifies the run (car, track, tyres, kinematics, settings, engine
        # version), so it is no longer the manifest fingerprint this record stored. The car is
        # still pinned by the manifest hash above; the run fingerprint is pinned by
        # tests/apexsim/test_run_fingerprint.py and gets recaptured with the next physics
        # re-baseline. What matters here is that it is no longer just the manifest hash, so the
        # record cannot silently go back to being one.
        assert new["run_hash"] != new["manifest_run_hash"], case
        assert new["passes_used"] == old["passes_used"], case

    for key in ("seam_speed_change_ms", "seam_gap_ms", "seam_excess_ms2",
                "speed_profile_sha256", "corner_loads_sha256",
                "ride_heights_sha256", "sector_times_sha256", "aero_balance_front"):
        assert new[key] == old[key], key
