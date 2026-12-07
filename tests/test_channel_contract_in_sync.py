"""The frontend's channel contract is generated from the Python ontology.

A generated artefact nobody regenerates is the same drift problem with extra
steps, so this test regenerates the contract in memory and fails when the
checked-in file no longer matches the map.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_exporter():
    path = ROOT / "scripts" / "export_channel_contract.py"
    spec = importlib.util.spec_from_file_location("export_channel_contract", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_checked_in_contract_matches_the_ontology_map():
    exporter = _load_exporter()
    expected = exporter.render(exporter.build_contract())
    actual = (ROOT / "frontend" / "lib" / "channelContract.json").read_text()
    assert actual == expected, (
        "frontend/lib/channelContract.json is out of date with "
        "_UNIVERSAL_ONTOLOGY_MAP. Run: python3 scripts/export_channel_contract.py"
    )


def test_contract_carries_aliases_and_units_for_every_channel():
    contract = json.loads((ROOT / "frontend" / "lib" / "channelContract.json").read_text())
    assert contract["version"] == 1
    channels = contract["channels"]
    assert "speed" in channels and "time" in channels
    for key, entry in channels.items():
        assert entry["aliases"], f"{key} has no aliases"
        assert entry["unit"], f"{key} has no canonical unit"
        for alias, scale in entry["aliases"].items():
            assert isinstance(scale, float)
    # The two header forms that started this: both spellings resolve to the same channel.
    speed = channels["speed"]
    assert "speed_kmh" in speed["aliases"]
    assert speed["aliases"]["speed_kmh"] == 1.0 / 3.6
    assert speed["units"]["km/h"] == 1.0 / 3.6
