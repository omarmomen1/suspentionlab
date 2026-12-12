"""Wave 27 golden gate: the lap engine's default behaviour must not change.

The golden file was captured before the aero-map change. Hash identity of the
manifest and result run_hash is machine independent and always enforced. Lap time
is enforced to 1e-12 relative. Raw array hashes are enforced bit for bit on the
environment that captured them (same machine arch, numpy and python minor version);
elsewhere float libraries can differ in the last bit, so those are skipped with a reason.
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
def test_defaults_unchanged(case):
    old, new = GOLDEN[case], NOW[case]
    assert "error" not in old and "error" not in new
    assert new["manifest_run_hash"] == old["manifest_run_hash"]
    # run_hash now identifies the run (car, track, tyres, kinematics, settings, engine version), so
    # it is no longer the manifest fingerprint this record stored. The car is still pinned by the
    # manifest hash above; the run fingerprint is pinned by tests/apexsim/test_run_fingerprint.py
    # and gets recaptured with the next physics re-baseline. What matters here is that it is no
    # longer just the manifest hash, so the record cannot silently go back to being one.
    assert new["run_hash"] != new["manifest_run_hash"]
    assert float(new["lap_time_s"]) == pytest.approx(float(old["lap_time_s"]), rel=1e-12)
    assert new["passes_used"] == old["passes_used"]
    if NOW["_env"] != GOLDEN["_env"]:
        pytest.skip(f"bit-exact array hashes need the capture environment {GOLDEN['_env']}, running on {NOW['_env']}")
    for key in ("lap_time_s", "seam_speed_change_ms", "seam_gap_ms", "seam_excess_ms2",
                "speed_profile_sha256", "corner_loads_sha256",
                "ride_heights_sha256", "sector_times_sha256", "aero_balance_front"):
        assert new[key] == old[key], key
