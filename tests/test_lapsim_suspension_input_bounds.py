"""A suspension input that cannot describe a car is refused at the route, with the field named.

Measured on master cb7fcab before this file existed:

- ``{"suspension": {"k_spring_front": 500.0}}`` on ``/lapsim/maneuver`` returned
  **500 "Internal server error"**. The refusal was correct and already existed
  (``DynamicVehicleParams.__post_init__`` raises "Spring stiffness must be at least
  1,000 N/m."), but it was raised while the route was building the parameter set,
  outside any handler, so the client was told the server had failed rather than that
  a field was wrong, and the sentence naming the parameter never left the process.
- ``{"suspension": {"k_arb_front": -5000.0}}`` returned **200 with a plausible
  maneuver** - peak tire utilisation, lateral force, the usual payload - for a bar
  with negative roll stiffness. Same for ``k_arb_rear``.
- ``{"parameters": {"driver_model": "nonsense"}}`` on a corner-exit maneuver and an
  unknown ``maneuver_type`` reached the solver, which raised ``ValueError`` naming the
  field, and the route's blanket ``except Exception`` turned both into 500 "See server
  logs with the request id." - the same defect one layer down.

Not covered here, and reported rather than fixed: a key in ``parameters`` that the
chosen maneuver type does not read is accepted and ignored. ``driver_model`` on a
STEP_STEER maneuver returns 200 because only the corner-exit branch looks at it, so a
caller cannot tell an applied option from a dropped one. Refusing the unknown key is
the wrong fix without knowing whether clients send a union of options per maneuver, so
it is left as a finding.

The bounds are input bounds, not modelling choices: a spring rate at or below zero,
and an anti-roll rate below zero, do not describe a suspension. The spring floor is
the solver's own (1,000 N/m), repeated at the request model so the refusal can name
the field; no physics number is invented here and ``src/suspensionlab/physics`` is
not touched.

Deliberately not bounded here: ``motion_ratio_front``/``motion_ratio_rear``. On the
14-DOF path that field is inert - ``DynamicVehicleParams`` declares it and nothing in
``dynamic_lap_sim.py`` reads it - so a bound would imply a consequence it does not
have. That is recorded as a finding, not fixed by a validator.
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

# The two comparison routes share the maneuver route's parameter build and its blanket
# handler, so they are checked with one case each rather than the whole matrix: the suite
# runs on a shared box and a full cross product is minutes of solver time for the same
# assertion.
_ALL_PATHS = ["/lapsim/maneuver"]
_SIBLING_PATHS = ["/lapsim/run", "/lapsim/maneuver/compare", "/lapsim/cross_validate"]

# (suspension overrides, the request path the refusal must name)
_IMPOSSIBLE = [
    ({"k_spring_front": 500.0}, "suspension.k_spring_front"),
    ({"k_spring_rear": 0.0}, "suspension.k_spring_rear"),
    ({"k_spring_front": -65_000.0}, "suspension.k_spring_front"),
    ({"k_arb_front": -5_000.0}, "suspension.k_arb_front"),
    ({"k_arb_rear": -1.0}, "suspension.k_arb_rear"),
]


@pytest.mark.parametrize("suspension,field", _IMPOSSIBLE)
@pytest.mark.parametrize("path", _ALL_PATHS)
def test_an_impossible_suspension_value_is_a_422_naming_the_field(path, suspension, field):
    body = dict(_TRACK, vehicle={"suspension": suspension}, maneuver_type="STEP_STEER")
    response = client.post(path, json=body)
    assert response.status_code == 422, (path, suspension, response.status_code, response.text)
    detail = response.json()["detail"]
    assert isinstance(detail, str), detail
    assert field in detail, (field, detail)
    # The old answer for this case: the server was blamed for a value the caller sent.
    assert "Internal server error" not in detail, detail


@pytest.mark.parametrize("path", _SIBLING_PATHS)
def test_a_sibling_route_refuses_the_same_value_the_same_way(path):
    body = dict(_TRACK, vehicle={"suspension": {"k_spring_front": 500.0}},
                maneuver_type="STEP_STEER")
    response = client.post(path, json=body)
    assert response.status_code == 422, (path, response.status_code, response.text)
    detail = response.json()["detail"]
    assert isinstance(detail, str), detail
    assert "suspension.k_spring_front" in detail, (path, detail)


@pytest.mark.parametrize("path", _ALL_PATHS)
def test_a_physical_suspension_still_solves(path):
    body = dict(
        _TRACK,
        vehicle={"suspension": {"k_spring_front": 65_000.0, "k_spring_rear": 85_000.0,
                                "k_arb_front": 25_000.0, "k_arb_rear": 18_000.0}},
        maneuver_type="STEP_STEER",
    )
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "maneuver",
    [
        {"maneuver_type": "CORNER_EXIT", "parameters": {"driver_model": "nonsense"}},
        {"maneuver_type": "THROTTLE_ON_CORNER_EXIT", "parameters": {"driver_model": ""}},
        {"maneuver_type": "NOT_A_MANEUVER"},
    ],
)
def test_a_solver_refusal_of_the_request_is_a_422_not_a_500(maneuver):
    """The solver's own ValueError names what was wrong; the route must not bury it.

    ``solve_transient_maneuver`` raises ValueError for a driver model or a maneuver
    type it does not implement. Those are refusals of the request, not internal
    faults, and the sentence it raises already says which field is wrong.
    """
    body = dict(_TRACK, vehicle={}, **maneuver)
    response = client.post("/lapsim/maneuver", json=body)
    assert response.status_code == 422, (maneuver, response.status_code, response.text)
    detail = response.json()["detail"]
    assert isinstance(detail, str), detail
    assert "driver_model" in detail or "maneuver" in detail.lower(), detail


# ---------------------------------------------------------------------------------------------
# The maneuver's own time base and starting speed. Same defect one field over: a value that
# cannot describe the test either runs anyway and reports success, or comes back as a server
# fault. Measured on master cb7fcab before this file: initial_speed_mps 0 returned 200 with
# 463.9 N of peak front lateral force, -5 returned 200 with 467.8 N, and parameters.duration_s
# of 0 or -1 returned 500 "Maneuver simulation failed".
# ---------------------------------------------------------------------------------------------

_IMPOSSIBLE_MANEUVER = [
    ({"initial_speed_mps": 0.0}, "initial_speed_mps"),
    ({"initial_speed_mps": -5.0}, "initial_speed_mps"),
    ({"parameters": {"duration_s": 0.0}}, "parameters.duration_s"),
    ({"parameters": {"duration_s": -1.0}}, "parameters.duration_s"),
]


@pytest.mark.parametrize("overrides,field", _IMPOSSIBLE_MANEUVER)
@pytest.mark.parametrize("path", ["/lapsim/maneuver", "/lapsim/maneuver/compare"])
def test_a_maneuver_that_cannot_be_run_is_a_422_naming_the_field(path, overrides, field):
    body = dict(_TRACK, vehicle={}, maneuver_type="STEP_STEER", **overrides)
    response = client.post(path, json=body)
    assert response.status_code == 422, (path, overrides, response.status_code, response.text)
    detail = response.json()["detail"]
    assert isinstance(detail, str), detail
    assert field in detail, (field, detail)
    assert "See server logs" not in detail, detail
