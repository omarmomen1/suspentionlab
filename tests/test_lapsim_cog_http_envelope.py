"""A centre of gravity outside the wheelbase is refused over HTTP, on every route that takes a vehicle.

The refusal is a 422 on all three routes, and the body names the field. The envelope is the
same on all three and it is not the one the aero_cd refusal uses:

* ``/lapsim/ggv`` validates ``aero_cd`` through FastAPI, so its 422 carries a top-level
  ``errors`` list of ``{field, code, msg}`` objects.
* ``/lapsim/run``, ``/lapsim/cross_validate`` and ``/lapsim/maneuver`` parse the vehicle block
  inside the handler and re-wrap any failure as ``HTTPException(422, f"Invalid vehicle
  parameters: {e}")``. The structured list that ``_parse_vehicle_input`` builds therefore
  arrives as text inside ``detail``: the field name ``mass_props.cog_dist_front`` survives,
  the list structure does not.

That difference is documented here rather than hidden. Unifying it means giving these routes a
typed body model, which is a larger change than the defect this file covers. The behaviour was
measured identical on master before and after #501 (solver routes on the pool).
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


@pytest.mark.parametrize(
    "path", ["/lapsim/run", "/lapsim/cross_validate", "/lapsim/maneuver"]
)
@pytest.mark.parametrize("cog", [3.0, -0.2, 2.6])
def test_a_cog_outside_the_wheelbase_is_a_422_naming_the_field(path, cog):
    body = dict(_TRACK, vehicle={"mass_props": {"wheelbase": 2.6, "cog_dist_front": cog}})
    response = client.post(path, json=body)
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    # Text envelope: the field name is inside the string, not in a structured list.
    assert isinstance(detail, str), detail
    assert "mass_props.cog_dist_front" in detail, detail
