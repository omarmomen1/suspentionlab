"""The speed unit a CSV header states must be honoured and converted to m/s.

A MoTeC or AiM export writes 'Speed (km/h)' or 'Speed [km/h]'. Before this test the
parser stamped those numbers as m/s unchanged, so a 180 km/h column reached the solver
as 180 m/s.
"""
from __future__ import annotations

import pytest

from suspensionlab.physics.telemetry_analysis import analyse_session


def _csv(header: str, value: float, n: int = 50) -> str:
    rows = "\n".join(f"{i * 0.01:.2f},{value}" for i in range(n))
    return f"Time (s),{header}\n{rows}\n"


@pytest.mark.parametrize(
    "header,value,expected",
    [
        ("Speed (km/h)", 180.0, 50.0),
        ("Speed [km/h]", 180.0, 50.0),
        ("Vehicle Speed (km/h)", 180.0, 50.0),
        ("Speed (mph)", 100.0, 44.704),
        ("Speed (m/s)", 50.0, 50.0),
    ],
)
def test_speed_unit_in_header_is_converted_to_mps(header, value, expected):
    result = analyse_session(_csv(header, value), None)
    assert result.channels["speed"][0] == pytest.approx(expected, rel=1e-6)


def test_bare_speed_header_is_assumed_mps_and_says_so():
    result = analyse_session(_csv("Speed", 180.0), None)
    assert result.channels["speed"][0] == pytest.approx(180.0)
    warnings = result.channel_info["speed"]["warnings"]
    assert any("carries no unit" in w and "m/s" in w for w in warnings)
