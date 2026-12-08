"""A track map that could not be drawn is not an empty track.

_get_track_coordinates answered a failed integration with empty arrays and
closure_error_m=0.0, which told the 2D map the loop closed perfectly while handing it no
geometry at all. The lap result is still valid; the map is the part that is missing, and the
response now says which.
"""
from __future__ import annotations

import pytest

from suspensionlab.backend.api.routes import lap_sim_routes as ls


@pytest.fixture()
def failing_integration(monkeypatch):
    import suspensionlab.physics.track_geometry as tg

    def _boom(*args, **kwargs):
        raise RuntimeError("integration diverged")

    monkeypatch.setattr(tg, "integrate_track_coordinates", _boom)


def test_a_failed_integration_never_reports_a_closed_empty_track(failing_integration):
    coords = ls._get_track_coordinates([0.0, 1.0, 2.0], [0.0, 0.1, 0.0])

    # The old return value was a dict claiming a closed loop with zero closure error and no
    # coordinates, which is the one thing the map could not detect as broken.
    assert not (
        isinstance(coords, dict)
        and coords.get("closure_error_m") == 0.0
        and not coords.get("x")
    ), "a failed integration reported a perfectly closed track with no coordinates"


def test_the_response_says_the_map_is_unavailable_and_why(failing_integration):
    coords, reason = ls._track_coordinates_or_reason([0.0, 1.0, 2.0], [0.0, 0.1, 0.0])

    assert coords is None
    assert reason and "could not be integrated" in reason


def test_a_run_too_short_to_draw_says_so():
    coords, reason = ls._track_coordinates_or_reason([0.0], [0.0])

    assert coords is None
    assert reason and "fewer than two samples" in reason
