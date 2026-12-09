"""tests/test_lapsim_terminal_velocity_drag_area.py
=================================================
Terminal velocity needs a drag area. A configuration with none has no terminal velocity,
and the two implementations of the property in `lap_sim.py` used to answer it differently:
`LapSimVehicleParams.terminal_velocity` floored the denominator, and
`LapSimVehicle.terminal_velocity` divided by it, so a zero drag coefficient raised
ZeroDivisionError and a negative one made the cube root return a complex number that
`float()` then rejected. The response that carried the second one published the number to
the client (`lap_sim_routes.py`, the GGV endpoint).

The choice made here is refusal, not a floored number: a floored denominator returns a
finite speed in the thousands of km/h for a car with no drag, and a number that cannot be
right is worse than an answer that says why it cannot be given. The floor is kept for a
drag area that is positive but vanishingly small, where a number does exist.
"""

import math

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.physics.lap_sim import (
    AeroMap,
    LapSimVehicle,
    MassProperties,
    PowertrainModel,
    _normalize_to_vehicle_params,
)
from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.physics.suspension_aero_coupling import SuspensionConfig
from suspensionlab.shared.models import PlanTier

client = TestClient(app)


@pytest.fixture(autouse=True)
def override_auth():
    mock_user = UserContext(
        user_id="00000000-0000-0000-0000-000000000000",
        plan=PlanTier.ENTERPRISE.value,
        email="engineer@suspensionlab.com",
        name="Test Engineer",
        onboarding_complete=True,
        is_admin=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: mock_user
    yield
    app.dependency_overrides.pop(verify_api_key, None)


def _vehicle(cd: float = 0.9, frontal_area: float = 1.6, rho_air: float = 1.225) -> LapSimVehicle:
    return LapSimVehicle(
        mass_props=MassProperties(total_mass=800.0),
        aero=AeroMap(cd_base=cd, frontal_area=frontal_area, rho_air=rho_air),
        powertrain=PowertrainModel(),
        tire_coeffs=TireCoeffs(),
        suspension=SuspensionConfig(),
    )


def test_zero_drag_area_is_refused_and_the_inputs_are_named():
    with pytest.raises(ValueError, match="positive drag area") as exc:
        _vehicle(cd=0.0).terminal_velocity()
    message = str(exc.value)
    assert "cd=0.0" in message and "frontal_area=1.6" in message


def test_negative_drag_area_is_refused_rather_than_returning_a_complex_root():
    with pytest.raises(ValueError, match="positive drag area"):
        _vehicle(cd=-0.9).terminal_velocity()


def test_a_tiny_positive_drag_area_still_returns_a_finite_speed():
    # The floor the older implementation used is kept where a terminal velocity does exist.
    v = _vehicle(cd=1e-12).terminal_velocity()
    assert math.isfinite(v) and v > 0.0


def test_both_implementations_answer_for_a_real_car():
    # They are not the same model - one is the drag-limited closed form, the other runs
    # Newton iterations with rolling resistance and downforce - so this pins that both
    # answer, not that they agree. That they disagree by about 2% is recorded in the
    # solver audit rather than fixed here.
    veh = _vehicle()
    vp = _normalize_to_vehicle_params(veh)
    for v in (veh.terminal_velocity(), vp.terminal_velocity()):
        assert math.isfinite(v) and 50.0 < v < 120.0


def test_both_implementations_refuse_the_same_configuration():
    veh = _vehicle(cd=0.0)
    vp = _normalize_to_vehicle_params(veh)
    for call in (veh.terminal_velocity, vp.terminal_velocity):
        with pytest.raises(ValueError, match="positive drag area"):
            call()


def test_ggv_endpoint_refuses_instead_of_500():
    # Refusal, not a number: the request is answered with a validation error that names the
    # field, and no terminal velocity comes back at all.
    response = client.get("/lapsim/ggv?mass=800.0&aero_cl=2.0&aero_cd=0.0&n_speeds=15")
    assert response.status_code == 422, response.text
    body = response.json()
    assert "terminal_velocity_kmh" not in body
    fields = [e["field"] for e in body.get("errors", [])]
    assert fields == ["aero_cd"], body


def test_ggv_endpoint_returns_a_finite_terminal_velocity_for_a_real_car():
    response = client.get("/lapsim/ggv?mass=800.0&aero_cl=2.0&aero_cd=0.9&n_speeds=15")
    assert response.status_code == 200, response.text
    v_kmh = response.json()["terminal_velocity_kmh"]
    assert isinstance(v_kmh, float) and math.isfinite(v_kmh) and v_kmh > 0.0
