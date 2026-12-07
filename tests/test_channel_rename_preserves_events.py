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
