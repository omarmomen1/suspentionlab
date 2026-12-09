"""The centre of gravity has to sit between the axles, and both paths have to agree on it.

``MassProperties.weight_dist_front`` divides the rear-axle distance by the wheelbase, so a
``cog_dist_front`` outside the wheelbase produced a weight share that was not a share: a
payload with a 3.0 m centre of gravity on a 2.6 m wheelbase reported -15.4 percent of the
weight on the front axle, and -0.2 m reported 107.7 percent. The constructor accepted both,
the request model accepted both, and the route applied the value straight onto the vehicle.

Two paths also disagreed about the same payload. The route floored the rear-axle distance at
0.5 m (``b_m=max(0.5, wheelbase - cog_dist_front)``) while ``MassProperties.b`` used the
unclamped difference, so a legal 0.4 m rear axle distance was simulated as 0.5 m and reported
as 0.4 m.

The choice made here is refusal on both paths, not a floor: a floor invents a distance the
payload does not support, which is the same failure as a floored drag area in the terminal
velocity fix.
"""

import pytest
from pydantic import ValidationError

from suspensionlab.backend.api.routes.lap_sim_routes import (
    VehicleInput,
    _build_dynamic_vehicle_params,
    _build_vehicle,
)
from suspensionlab.physics.lap_sim import MassProperties


def test_mass_properties_refuses_a_cog_ahead_of_the_front_axle():
    with pytest.raises(ValueError, match="cog_dist_front"):
        MassProperties(total_mass=800.0, wheelbase=2.6, cog_dist_front=3.0)


def test_mass_properties_refuses_a_cog_behind_the_rear_axle():
    with pytest.raises(ValueError, match="cog_dist_front"):
        MassProperties(total_mass=800.0, wheelbase=2.6, cog_dist_front=-0.2)


def test_mass_properties_refuses_a_cog_on_an_axle():
    with pytest.raises(ValueError, match="cog_dist_front"):
        MassProperties(total_mass=800.0, wheelbase=2.6, cog_dist_front=2.6)


def test_every_accepted_cog_gives_a_share_between_zero_and_one():
    for cog in (0.1, 0.65, 1.3, 2.59):
        mp = MassProperties(total_mass=800.0, wheelbase=2.6, cog_dist_front=cog)
        assert 0.0 < mp.weight_dist_front < 1.0


def test_the_route_and_the_model_report_the_same_rear_axle_distance():
    # 0.4 m is a short but legal rear-axle distance. The route floored it at 0.5 m.
    payload = {"mass_props": {"wheelbase": 2.6, "cog_dist_front": 2.2}}
    vehicle = _build_vehicle(VehicleInput(**payload))
    params = _build_dynamic_vehicle_params(vehicle, VehicleInput(**payload))
    assert params.b_m == pytest.approx(vehicle.mass_props.b)
    assert params.b_m == pytest.approx(0.4)


def test_a_payload_whose_cog_is_outside_the_wheelbase_is_refused_at_parse_time():
    with pytest.raises(ValidationError) as excinfo:
        VehicleInput(**{"mass_props": {"wheelbase": 2.6, "cog_dist_front": 3.0}})
    assert "cog_dist_front" in str(excinfo.value)


def test_an_override_without_a_wheelbase_is_refused_with_422():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as excinfo:
        _build_vehicle(VehicleInput(**{"mass_props": {"cog_dist_front": 3.5}}))
    assert excinfo.value.status_code == 422
    assert "cog_dist_front" in str(excinfo.value.detail)


def test_the_endpoint_answers_a_bad_cog_with_422_naming_the_field():
    # Imported here so the rest of the file still runs on a tree without the helper.
    from fastapi import HTTPException
    from suspensionlab.backend.api.routes.lap_sim_routes import _parse_vehicle_input

    with pytest.raises(HTTPException) as excinfo:
        _parse_vehicle_input({"mass_props": {"wheelbase": 2.6, "cog_dist_front": 3.0}})
    assert excinfo.value.status_code == 422
    fields = [e["field"] for e in excinfo.value.detail["errors"]]
    assert fields == ["mass_props.cog_dist_front"], excinfo.value.detail
