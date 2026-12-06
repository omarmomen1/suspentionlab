"""Wave 27 golden gate: the lap engine's default behaviour must not change.

The golden file was captured before the aero-map change. Lap time is enforced to 1e-12
relative. Raw array hashes are enforced bit for bit on the environment that captured them
(same machine arch, numpy and python minor version); elsewhere float libraries can differ
in the last bit, so those are skipped with a reason.

What this file owns is the numbers: the computed outputs, and the values and units the
engine was given. It no longer asserts a run hash over the manifest, because that hash also
covers provenance tags, uncertainty and citation prose. A corrected provenance tag is not a
physics regression, and coupling the two made honesty look like one: PR #233 re-tagged the
FSAE preset's mass, wheelbase and tracks from PUBLISHED_REF to ASSUMED_DEFAULT without
changing a single computed number, and this file went red. The claims have their own gate in
tests/apexsim/test_golden_engine_provenance.py, which fails loudly when a tier or an
uncertainty moves.
"""
import json
import pathlib

import pytest

from suspensionlab.apexsim.presets import vehicle_presets

from tests.apexsim.golden_capture import capture
from tests.apexsim.manifest_capture import manifest_values_sha256

GOLDEN = json.loads((pathlib.Path(__file__).parent / "golden" / "engine_defaults.json").read_text())
MANIFEST = json.loads((pathlib.Path(__file__).parent / "golden" / "engine_manifest.json").read_text())
NOW = capture()


def _cases():
    return sorted(k for k in GOLDEN if not k.startswith("_"))


@pytest.mark.parametrize("case", _cases())
def test_defaults_unchanged(case):
    old, new = GOLDEN[case], NOW[case]
    assert "error" not in old and "error" not in new
    preset_id = case.split("|")[0]
    values_hash = manifest_values_sha256(vehicle_presets()[preset_id])
    assert values_hash == MANIFEST[preset_id]["manifest_values_sha256"], (
        f"{preset_id}: the values or units the engine was given have changed. That is a change to the "
        "physics, not to a claim about it; if it is intended, re-capture the golden."
    )
    assert float(new["lap_time_s"]) == pytest.approx(float(old["lap_time_s"]), rel=1e-12)
    assert new["passes_used"] == old["passes_used"]
    if NOW["_env"] != GOLDEN["_env"]:
        pytest.skip(f"bit-exact array hashes need the capture environment {GOLDEN['_env']}, running on {NOW['_env']}")
    for key in ("lap_time_s", "closure_residual_ms", "speed_profile_sha256", "corner_loads_sha256",
                "ride_heights_sha256", "sector_times_sha256", "aero_balance_front"):
        assert new[key] == old[key], key
