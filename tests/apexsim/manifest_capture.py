"""Capture what each reference preset feeds the engine and what it claims about it.

The golden in ``golden/engine_defaults.json`` holds what the engine computes. This
capture holds the other half of the gate: the numbers the manifest supplies, and the
claim attached to each of them (provenance tier and uncertainty).

They are kept apart because they move for different reasons. A tier or an uncertainty
changing is a *claim* changing, and it has to be a deliberate, reviewed edit. A value
changing is the physics moving. One manifest hash covering both made a corrected
citation look exactly like a physics regression (PR #233 and #209 both fail the golden
on a run hash that only moved because a provenance tag did).

Run ``python -m tests.apexsim.manifest_capture`` to print the JSON for the ledger.
"""
from __future__ import annotations

import hashlib
import json

from suspensionlab.apexsim.presets import vehicle_presets


def manifest_values_sha256(manifest) -> str:
    """SHA-256 over the values and units the engine is given, and nothing about claims.

    Identity fields are included so a preset cannot be swapped for another with the same
    numbers. Provenance tags, uncertainty and the citation prose are deliberately out:
    they are not inputs to the physics, and they are pinned by the claims ledger.
    """
    payload = {
        "vehicle_id": manifest.vehicle_id,
        "tire_front_id": manifest.tire_front_id,
        "tire_rear_id": manifest.tire_rear_id,
        "quantities": {
            name: {"value": repr(float(q.value)), "unit": q.unit}
            for name, q in sorted(manifest.quantities.items())
        },
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def manifest_claims(manifest) -> dict:
    """Everything the manifest claims about each number: its tier, its uncertainty and the
    citation behind it. Prose changes are claim changes, so they are recorded here too."""
    return {
        name: {
            "tier": q.provenance.value,
            "uncertainty_abs": q.uncertainty_abs,
            "uncertainty_rel": q.uncertainty_rel,
            "source_ref": q.source_ref,
        }
        for name, q in sorted(manifest.quantities.items())
    }


def capture() -> dict:
    out = {}
    for preset_id, manifest in sorted(vehicle_presets().items()):
        out[preset_id] = {
            "manifest_values_sha256": manifest_values_sha256(manifest),
            "references": {k: manifest.references[k] for k in sorted(manifest.references)},
            "claims": manifest_claims(manifest),
        }
    return out


if __name__ == "__main__":
    print(json.dumps(capture(), indent=2, sort_keys=True))
