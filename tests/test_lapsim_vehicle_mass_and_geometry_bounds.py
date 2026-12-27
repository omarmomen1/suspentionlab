"""A vehicle whose mass or geometry cannot exist is refused at the route, naming the field.

Measured on master cb7fcab, on ``/lapsim/run`` with a valid track:

- ``{"vehicle": {"mass": -100}}`` returned **200 with a completed lap of 79.67 s**.
- ``{"vehicle": {"mass_props": {"total_mass": -100}}}`` returned **200, 79.67 s**.
- ``{"vehicle": {"mass_props": {"wheelbase": -1}}}`` returned **200** with a 1000.0 s lap.
- ``{"vehicle": {"mass_props": {"cog_dist_front": 5.0}}}`` (wheelbase 2.7 m) returned
  **200, 78.30 s**: a centre of gravity 2.3 m behind the rear axle.
- ``{"vehicle": {"mass_props": {"h_cog": -1.0}}}`` returned **200, 19.35 s**: a centre
  of gravity one metre below the road.
- ``{"vehicle": {"mass_props": {"track_front": 0.0}}}`` returned **500**, a server fault
  for a value the caller sent.

``MassProperties.__post_init__`` already refuses a non-positive mass, wheelbase or track.
The route does not get that check, because it constructs the dataclass and then assigns the
request's values onto it field by field, so every bound is bypassed by assignment. That is
the whole defect: the guard exists and the write path steps around it.

The bounds here are impossibilities, not modelling choices: mass, wheelbase, track and the
front-axle-to-CoG distance must be strictly positive, a CoG cannot be below the road, and
the CoG must sit between the axles (``cog_dist_front < wheelbase``). No number is invented
and ``src/suspensionlab/physics`` is not touched. How heavy or how high a real car may be
is a modelling question and is deliberately not bounded.
"""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def override_auth():
    user = UserContext(
        user_id="00000000-0000-0000-0000-000000000000",
        plan=PlanTier.ENTERPRISE.value,
        email="engineer@suspensionlab.com",
        name="Test Engineer",
        onboarding_complete=True,
        is_admin=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    yield
    app.dependency_overrides.pop(verify_api_key, None)


_N = 100
_TRACK = {
    "distances": np.linspace(0, 1000, _N).tolist(),
    "curvatures": (0.01 * np.sin(np.linspace(0, np.pi, _N))).tolist(),
}

_IMPOSSIBLE = [
    ({"mass": -100.0}, "mass"),
    ({"mass": 0.0}, "mass"),
    ({"mass_props": {"total_mass": -100.0}}, "mass_props.total_mass"),
    ({"mass_props": {"total_mass": 0.0}}, "mass_props.total_mass"),
    ({"mass_props": {"wheelbase": -1.0}}, "mass_props.wheelbase"),
    ({"mass_props": {"track_front": 0.0}}, "mass_props.track_front"),
    ({"mass_props": {"track_rear": -1.5}}, "mass_props.track_rear"),
    ({"mass_props": {"cog_dist_front": 0.0}}, "mass_props.cog_dist_front"),
    ({"mass_props": {"cog_dist_front": 5.0}}, "mass_props.cog_dist_front"),
    ({"mass_props": {"h_cog": -1.0}}, "mass_props.h_cog"),
]


@pytest.mark.parametrize("vehicle,field", _IMPOSSIBLE)
def test_an_impossible_vehicle_is_a_422_naming_the_field(vehicle, field):
    body = dict(_TRACK, vehicle=vehicle)
    response = client.post("/lapsim/run", json=body)
    assert response.status_code == 422, (vehicle, response.status_code, response.text)
    detail = response.json()["detail"]
    assert isinstance(detail, str), detail
    assert field in detail, (field, detail)
    # What the caller got before: a lap, or a server fault.
    assert "Internal Server Error" not in detail, detail


@pytest.mark.parametrize("path", ["/lapsim/run", "/lapsim/maneuver"])
def test_a_physical_vehicle_still_solves(path):
    body = dict(
        _TRACK,
        vehicle={"mass": 900.0,
                 "mass_props": {"total_mass": 900.0, "wheelbase": 2.65,
                                "cog_dist_front": 1.20, "track_front": 1.55,
                                "track_rear": 1.50, "h_cog": 0.30}},
        maneuver_type="STEP_STEER",
    )
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text


def test_the_coG_must_sit_between_the_axles_even_when_only_one_side_is_sent():
    """The check is on the effective geometry, not on the fields that were sent.

    A wheelbase short enough to leave no rear-axle distance is impossible whether the CoG
    distance came from the request or from the default, so it is refused either way.
    """
    body = dict(_TRACK, vehicle={"mass_props": {"wheelbase": 1.0}})
    response = client.post("/lapsim/run", json=body)
    assert response.status_code == 422, (response.status_code, response.text)
    detail = response.json()["detail"]
    assert "cog_dist_front" in detail, detail
