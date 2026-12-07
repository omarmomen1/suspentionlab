"""Export the channel ontology as the JSON contract the frontend reads.

The Python map in suspensionlab/physics/telemetry_dataset.py is the only place that
knows a channel's aliases, its canonical unit and the conversion into it. The
frontend kept a hand-written copy of the same knowledge, and the two drifted: a
"Speed (km/h)" header mapped on one side and not the other.

Run this after changing the map:
    python3 scripts/export_channel_contract.py
tests/test_channel_contract_in_sync.py fails if the checked-in file and the map
disagree, so the generated file cannot go stale.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from suspensionlab.physics.telemetry_dataset import (  # noqa: E402
    _EXACT_ONLY_ALIASES,
    _UNIVERSAL_ONTOLOGY_MAP,
)

CONTRACT_PATH = Path(__file__).resolve().parents[1] / "frontend" / "lib" / "channelContract.json"


def _normalize(pattern: str) -> str:
    """One spelling for a header name: lower case, runs of non-alphanumerics become '_'."""
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", pattern.lower())).strip("_")


def build_contract() -> dict:
    channels: dict[str, dict] = {}
    for pattern, key, source_unit, scale, _offset in _UNIVERSAL_ONTOLOGY_MAP:
        entry = channels.setdefault(key, {"unit": None, "aliases": {}, "units": {}})
        alias = _normalize(pattern)
        entry["aliases"].setdefault(alias, scale)
        if source_unit:
            entry["units"].setdefault(source_unit, scale)
    for key, aliases in _EXACT_ONLY_ALIASES.items():
        entry = channels.setdefault(key, {"unit": None, "aliases": {}, "units": {}})
        entry["exact_aliases"] = sorted(aliases)
    for key, entry in channels.items():
        entry.setdefault("exact_aliases", [])
        # The channel is posted under its ontology name; the field stays so the
        # contract shape does not change under the frontend.
        entry["api_key"] = key
    for entry in channels.values():
        # The canonical unit is the one its plain alias is read in; the map's first
        # entry for a channel names it.
        entry["unit"] = next(iter(entry["units"])) if entry["units"] else None
        entry["aliases"] = dict(sorted(entry["aliases"].items()))
        entry["units"] = dict(sorted(entry["units"].items()))
    return {
        "version": 1,
        "generated_from": "src/suspensionlab/physics/telemetry_dataset.py::_UNIVERSAL_ONTOLOGY_MAP",
        "note": "Generated. Do not edit by hand. Run python3 scripts/export_channel_contract.py.",
        "channels": dict(sorted(channels.items())),
    }


def render(contract: dict) -> str:
    return json.dumps(contract, indent=2, sort_keys=False) + "\n"


def main() -> None:
    CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_PATH.write_text(render(build_contract()))
    print(f"wrote {CONTRACT_PATH}")


if __name__ == "__main__":
    main()
