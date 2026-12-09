"""A centre of gravity outside the wheelbase is refused over HTTP, on every route that takes a vehicle.

The refusal is a 422 on all three routes, and the body names the field.

The envelope used to differ from ``/lapsim/ggv``: the three routes re-wrapped every failure from
the vehicle block as ``HTTPException(422, f"Invalid vehicle parameters: {e}")``, which flattened the
structured list that ``_parse_vehicle_input`` builds into text, so the field name survived and the
list structure did not.

That changed when the enclosing catch-alls gained ``except HTTPException: raise`` (the fix
``test_no_new_swallowed_refusals`` asks for). A refusal now passes through the handler untouched, so
all four routes carry the same envelope: a top-level ``errors`` list of ``{field, code, msg}``. This
file asserts that structured envelope, which is stricter than the text it used to assert: the field
is named as a field, not as a substring of a message.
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
    # Structured envelope, same as /lapsim/ggv: the field is named as a field.
    assert isinstance(detail, dict), detail
    fields = [err["field"] for err in detail["errors"]]
    assert "mass_props.cog_dist_front" in fields, detail
