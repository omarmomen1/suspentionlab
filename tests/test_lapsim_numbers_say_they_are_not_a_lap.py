"""A non-converged lap-sim run keeps its numbers but says what they are not.

The page refused the lap time and published the rest: a reader saw NOT CONVERGED and, directly beneath
it, a top speed and a cornering g that looked like results. Withholding them would hide that the solver
ran and that the numbers describe something real, so they stay and are labelled - and the payload
carries a machine-readable flag, so a consumer does not have to parse a sentence to know.
"""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.api.routes.lap_sim_routes import _result_to_dict
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.physics.lap_sim import simulate_lap

PAYLOAD = {
    "track": "spa",
    "vehicle": {"mass": 800.0, "aero_cl": 2.2, "aero_cd": 0.9},
    "suspension": {
        "k_spring_f": 65000.0,
        "k_spring_r": 85000.0,
        "k_arb_f": 25000.0,
        "k_arb_r": 18000.0,
        "roll_center_f_m": 0.05,
        "roll_center_r_m": 0.08,
        "cg_height_m": 0.30,
    },
}


@pytest.fixture()
def client():
    mock_user = MagicMock()
    mock_user.is_trial = False
    mock_user.is_admin = True
    mock_user.user_id = "test-user-id"
    mock_user.plan = "PRO"
    app.dependency_overrides[verify_api_key] = lambda: mock_user
    yield TestClient(app)
    app.dependency_overrides.pop(verify_api_key, None)


def test_a_converged_run_says_it_is_cyclic(client):
    response = client.post("/api/v1/lap-sim/simulate", json=PAYLOAD)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["solver_converged"] is True
    assert body["lap_is_cyclic"] is True


def test_a_refused_run_says_its_numbers_are_not_a_lap():
    run = simulate_lap(track="spa")
    run.solver_converged = False
    run.solver_warnings = ["Cyclic closure did not converge"]

    payload = _result_to_dict(run)

    assert payload["solver_converged"] is False
    assert payload["lap_is_cyclic"] is False
    # The numbers are still there - they describe the run - and the lap time is not.
    assert payload["max_speed_kmh"] == pytest.approx(run.max_speed_kmh)
    assert payload["lap_time_s"] is None
    assert payload["total_time_s"] is None
