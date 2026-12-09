"""Impossible powertrain and aero numbers are refused at the route, with the field named.

Before this file, these reached the solver. Measured on master 60c46fc4: a rev limit of -100 and a
drivetrain loss of 5.0 returned 200 with a plausible lap time (408.47 s and 17.10 s against an
18.11 s baseline), a wheel radius of 0 returned 500 "Simulation failed due to numerical convergence
or invalid input parameters", and a frontal area of -1 returned 200 with a 25.17 s lap.

The bounds live in the request model and the route layer, not in src/suspensionlab/physics/lap_sim.py,
which is frozen. cl_base is deliberately not bounded: a negative lift coefficient is real on some
cars, and the line between a real one and nonsense is a modelling decision, not an input bound.
"""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

client = TestClient(app)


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

_CASES = [
    ({"powertrain": {"wheel_radius": 0.0}}, "powertrain.wheel_radius"),
    ({"powertrain": {"wheel_radius": -0.3}}, "powertrain.wheel_radius"),
    ({"powertrain": {"rev_limit": -100.0}}, "powertrain.rev_limit"),
    ({"powertrain": {"rev_limit": 0.0}}, "powertrain.rev_limit"),
    ({"powertrain": {"drivetrain_loss": 5.0}}, "powertrain.drivetrain_loss"),
    ({"powertrain": {"drivetrain_loss": 1.0}}, "powertrain.drivetrain_loss"),
    ({"powertrain": {"drivetrain_loss": -0.1}}, "powertrain.drivetrain_loss"),
    ({"aero": {"frontal_area": -1.0}}, "aero.frontal_area"),
    ({"aero": {"cd_base": 0.0}}, "aero.cd_base"),
]


@pytest.mark.parametrize("vehicle,field", _CASES)
@pytest.mark.parametrize("path", ["/lapsim/run", "/lapsim/cross_validate", "/lapsim/maneuver"])
def test_an_impossible_value_is_a_422_naming_the_field(path, vehicle, field):
    body = dict(_TRACK, vehicle=vehicle)
    response = client.post(path, json=body)
    assert response.status_code == 422, (path, vehicle, response.status_code, response.text)
    detail = response.json()["detail"]
    assert isinstance(detail, str), detail
    assert field in detail, (field, detail)
    assert "track or telemetry" not in detail, detail


def test_a_valid_vehicle_still_solves():
    body = dict(_TRACK, vehicle={"powertrain": {"rev_limit": 7500.0, "wheel_radius": 0.33,
                                                "drivetrain_loss": 0.08},
                                 "aero": {"cd_base": 0.72, "frontal_area": 2.1}})
    response = client.post("/lapsim/run", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["lap_completed"] is True
