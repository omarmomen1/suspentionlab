"""Renaming a channel must not change what the detector reports.

The pages used to post brake, throttle, engine_rpm and steer; the ontology calls
those brake_bar, throttle_pct, rpm and steer_deg. The detector bridges both with
fallback lists, so this test pins that: the same numbers under either name set
must produce the same events, in the same order, at the same positions.
"""
from __future__ import annotations

import math

from suspensionlab.physics.telemetry_analysis import detect_all_vehicle_dynamics_events

T = [i * 0.01 for i in range(400)]


def _signals() -> dict:
    return {
        "lat_g": [1.4 * math.sin(t * 3.0) for t in T],
        "long_g": [0.6 * math.sin(t * 1.5) for t in T],
        "brake": [12.0 + 9.0 * math.sin(t * 6.0) for t in T],
        "throttle": [50.0 + 20.0 * math.sin(t * 2.0) for t in T],
        "steer": [2.0 * math.sin(t * 4.0) for t in T],
    }


RENAMES = {
    "brake": "brake_bar",
    "throttle": "throttle_pct",
    "steer": "steer_deg",
}


def _body(names: str) -> dict:
    body = {"time": T}
    for key, values in _signals().items():
        body[RENAMES.get(key, key) if names == "ontology" else key] = values
    return body


def _events(body: dict):
    return [
        (event.event_type, round(float(event.start_time), 4), round(float(event.end_time), 4), tuple(event.channels))
        for event in detect_all_vehicle_dynamics_events(body)
    ]


def test_both_name_sets_produce_the_same_events():
    page_events = _events(_body("page"))
    ontology_events = _events(_body("ontology"))
    assert page_events, "the fixture must produce events, or the comparison proves nothing"
    assert ontology_events == page_events


def test_brake_and_throttle_are_read_under_either_name():
    brake_only = {"time": T, "brake": _signals()["brake"]}
    brake_bar_only = {"time": T, "brake_bar": _signals()["brake"]}
    assert _events(brake_bar_only) == _events(brake_only)
    assert any(event[0] == "BRAKING_ONSET" for event in _events(brake_only))


def test_the_names_it_compares_are_the_ones_the_contract_declares():
    """Pin the rename to the vocabulary the detector actually carries.

    The two tests above compare name sets against each other, which they would also do on a file
    that had no bridge at all: both bodies would simply be read under whatever names the old
    detector knew. This one reads the mapping itself, so it fails on a detector that does not carry
    the ontology names, which is the drift it is here to catch.
    """
    from suspensionlab.physics import telemetry_dataset as td

    for page_name, ontology_name in RENAMES.items():
        assert td.resolve_channel_mapping(page_name)[0] == ontology_name, page_name
        assert td.resolve_channel_mapping(ontology_name)[0] == ontology_name, ontology_name

    # A single-letter token must be exact-only, or "t" substring-matches throttle and "v" matches
    # any header containing a v.
    assert td.resolve_channel_mapping("t")[0] == "time"
    assert td.resolve_channel_mapping("v")[0] == "speed"
    assert "t" in td._EXACT_ONLY_ALIASES["time"]
    assert "v" in td._EXACT_ONLY_ALIASES["speed"]
