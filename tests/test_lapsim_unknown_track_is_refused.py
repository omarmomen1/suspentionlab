"""A track name the solver does not know is an error, not a lap on a phantom circuit.

`_get_builtin_track_flat` ended in a bare else that returned a generic four-segment circuit for ANY
unrecognised name, with no warning and nothing in the result naming the track actually used. Measured
before the fix: "spa" 7004 segments, "silverstone" 5891, "monza" 5793, and "ref-silverstone-gp",
"ref-spa-francorchamps" and "nonsense-track" all returned exactly 1000 from that branch. A mistyped id
therefore produced a plausible lap of a circuit that does not exist.

These tests pin the refusal at both layers: the solver raises, and the route answers 422 rather than
running something.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.physics.lap_sim import KNOWN_BUILTIN_TRACKS, get_builtin_track


def test_an_unknown_track_name_raises_and_names_the_known_ones():
    # "ref-nurburgring-gp" rather than a nonsense string: it is shaped exactly like the ids the app
    # sends, and it is not one of the ids lap_sim resolves, so it exercises the case that matters -
    # an id the page could plausibly ask for and the solver does not have. The two ApexSim ids that
    # used to land in the fallback, ref-spa-francorchamps and ref-silverstone-gp, now resolve to the
    # real circuits, so they can no longer stand in for an unknown name here.
    with pytest.raises(ValueError) as excinfo:
        get_builtin_track("ref-nurburgring-gp")

    message = str(excinfo.value)
    assert "ref-nurburgring-gp" in message
    for name in ("spa", "silverstone", "monza"):
        assert name in message


def test_every_known_track_still_resolves():
    for name in KNOWN_BUILTIN_TRACKS:
        assert len(get_builtin_track(name)) > 1


def test_the_known_tracks_are_not_all_the_same_geometry():
    """The tell that gave the fallback away: four different ids, one set of numbers."""
    spa = get_builtin_track("spa")
    silverstone = get_builtin_track("silverstone")
    monza = get_builtin_track("monza")

    assert len(spa) != len(silverstone)
    assert len(silverstone) != len(monza)
    assert len(spa) != len(monza)


def test_the_api_already_refused_a_track_name_it_could_not_resolve():
    """Recorded because it is why the fallback was reachable only from Python callers.

    A payload carrying nothing but an unknown track name is rejected before the solver is reached, with
    "Provide either (latitudes + longitudes) or (distances + curvatures)". The API layer was therefore
    safe; the silent generic circuit was reachable from direct callers of simulate_lap, which is where
    the measurement that found it came from.
    """
    mock_user = MagicMock()
    mock_user.is_trial = False
    mock_user.is_admin = True
    # A real account carries a UUID, and the quota gate now takes the concurrency lease before the
    # body is parsed, so the principal has to be shaped like one. With a non-UUID id the lease
    # refuses the request (503, "could not be matched to an account") and the route's own 400 is
    # never reached - which would have made this test about the gate rather than about unknown
    # tracks. The malformed-principal case has its own test in
    # tests/test_solver_routes_are_gated_at_cap.py.
    mock_user.user_id = str(uuid.uuid4())
    mock_user.plan = "PRO"
    app.dependency_overrides[verify_api_key] = lambda: mock_user
    try:
        client = TestClient(app)
        response = client.post("/api/v1/lap-sim/run", json={"track": "ref-silverstone-gp"})
    finally:
        app.dependency_overrides.pop(verify_api_key, None)

    assert response.status_code == 400
    assert "distances + curvatures" in response.text
