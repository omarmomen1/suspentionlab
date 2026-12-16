"""`use_coupling` is refused on the server, not defaulted off on the client.

The coupled iteration evaluates a ride-height-dependent aero map. Every vehicle this API can
express is one static cl_base/cd_base pair, so a caller who sets the flag puts a race-car aero map
(the AeroMap default is cl 2.20 / cd 0.90 over 1.60 m2, a drag area of 1.44 m2) on whatever vehicle
they sent - including a road car. The frontend never sets the flag, so the product is unaffected;
a direct API caller can, which is the case these tests pin.

These are route-level on purpose: the guard has to hold for every route that builds a vehicle from
request input, not only for the one that was tested.
"""
import pytest

BODY = {
    "track": "spa",
    "vehicle": {"mass": 1500.0, "aero_cl": 1.0, "aero_cd": 0.35},
    "suspension": {"k_spring_f": 30000.0, "k_spring_r": 35000.0},
}


def _with_flag():
    body = {k: (dict(v) if isinstance(v, dict) else v) for k, v in BODY.items()}
    body["vehicle"]["use_coupling"] = True
    return body


@pytest.mark.asyncio
async def test_the_coupled_iteration_is_refused_with_422(authenticated_client):
    resp = await authenticated_client.post("/api/v1/lap-sim/simulate", json=_with_flag())
    assert resp.status_code == 422, f"use_coupling must be refused, got {resp.status_code}: {resp.text[:300]}"
    detail = str(resp.json())
    assert "use_coupling" in detail
    # The sentence says why, so a caller is not left guessing which profile would be acceptable.
    assert "ride height" in detail


@pytest.mark.asyncio
async def test_the_same_vehicle_without_the_flag_still_runs(authenticated_client):
    resp = await authenticated_client.post("/api/v1/lap-sim/simulate", json=BODY)
    assert resp.status_code == 200, f"a vehicle without the flag must still solve, got {resp.status_code}: {resp.text[:300]}"


def test_the_guard_lives_where_every_route_builds_a_vehicle():
    """A guard on the request model would be bypassed by any route that builds one another way.

    `_build_vehicle` is the single constructor every lap-sim route calls, so the refusal is checked
    there rather than in one handler.
    """
    from suspensionlab.backend.api.routes.lap_sim_routes import _build_vehicle, VehicleInput
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        _build_vehicle(VehicleInput(use_coupling=True))
    assert exc.value.status_code == 422
    assert "use_coupling" in str(exc.value.detail)
