"""The other half of the golden gate: what each reference preset claims about its numbers.

``test_golden_engine_defaults.py`` owns the numbers: what the engine computes, and the values
and units it was given. This file owns the claims attached to those values: the provenance
tier and the uncertainty.

They are separate because they move for different reasons, and because coupling them made
honesty look like a regression. The golden used to assert a run hash over the whole manifest,
provenance tags included, so PR #233 - which re-tagged the FSAE preset's mass, wheelbase and
tracks from PUBLISHED_REF to ASSUMED_DEFAULT and changed no computed number at all - went red,
and PR #209 "fixed" it by re-capturing the golden. Correcting a false citation should not
require editing a physics baseline, and a provenance tag should not be able to move without
anyone noticing.

A tier or an uncertainty changing fails here, on its own, with the exact per-quantity diff.
The intended way to change one is to update ``golden/engine_manifest.json`` in the same
commit, so the change is reviewed as a claim and not smuggled in as a physics update.
"""
import json
import pathlib

import pytest

from suspensionlab.apexsim.presets import vehicle_presets

from tests.apexsim.manifest_capture import manifest_claims

LEDGER = json.loads((pathlib.Path(__file__).parent / "golden" / "engine_manifest.json").read_text())
PRESETS = vehicle_presets()


def _claim_diff(preset_id: str) -> list:
    now = manifest_claims(PRESETS[preset_id])
    recorded = LEDGER[preset_id]["claims"]
    lines = []
    for name in sorted(set(now) | set(recorded)):
        if name not in recorded:
            lines.append(f"{name}: supplied now, never recorded (tier {now[name]['tier']})")
            continue
        if name not in now:
            lines.append(f"{name}: no longer supplied (was {recorded[name]['tier']})")
            continue
        for field in ("tier", "uncertainty_abs", "uncertainty_rel", "source_ref"):
            if now[name][field] != recorded[name][field]:
                lines.append(f"{name}: {field} {recorded[name][field]!r} -> {now[name][field]!r}")
    return lines


@pytest.mark.parametrize("preset_id", sorted(LEDGER))
def test_the_claims_about_each_number_are_unchanged(preset_id):
    diff = _claim_diff(preset_id)
    assert not diff, (
        f"{preset_id}: what the manifest claims about its numbers has changed.\n  "
        + "\n  ".join(diff)
        + "\nIf the new claim is the intended one, update tests/apexsim/golden/engine_manifest.json "
        "in the same commit, so the change is reviewed as a claim. If it is not intended, the claim "
        "is wrong and the number is being described as something it is not."
    )


@pytest.mark.parametrize("preset_id", sorted(LEDGER))
def test_the_preset_citations_are_unchanged(preset_id):
    now = {k: PRESETS[preset_id].references[k] for k in sorted(PRESETS[preset_id].references)}
    recorded = LEDGER[preset_id]["references"]
    changed = {k: (recorded.get(k), now.get(k)) for k in set(recorded) | set(now) if recorded.get(k) != now.get(k)}
    assert not changed, (
        f"{preset_id}: the preset's own citations changed:\n  "
        + "\n  ".join(f"{k}: {old!r} -> {new!r}" for k, (old, new) in sorted(changed.items()))
    )


@pytest.mark.parametrize("preset_id", sorted(LEDGER))
def test_every_number_carries_a_recorded_claim(preset_id):
    """A quantity added to a preset cannot arrive with no recorded tier."""
    now = manifest_claims(PRESETS[preset_id])
    assert set(now) == set(LEDGER[preset_id]["claims"])
