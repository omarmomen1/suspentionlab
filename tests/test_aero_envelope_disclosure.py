"""The 14-DOF lap must say when its aero figures are an extrapolation, and change nothing else.

The defect: `dynamic_lap_sim.py` calls the aero map's plain `evaluate()`, so the verdict that
`evaluate_5d` returns (EXTRAPOLATED, "outside validated envelope") was never computed on this
path. A lap that ran 89.7% of its length below the map's 20 mm front ride height came back with
`solver_warnings: []` and `status: SIMULATION_ESTIMATE`.

These tests hold both halves of the fix: the disclosure appears, and every number in the payload
is identical to the last decimal.
"""
from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from suspensionlab.backend.api.aero_envelope_disclosure import (
    SOLVER_RIDE_HEIGHT_FLOOR_MM,
    annotate_aero_envelope,
)
from suspensionlab.backend.api.routes.lap_sim_routes import (
    _build_dynamic_vehicle_params,
    _build_vehicle,
    _solve_dynamic_lap_payload,
)
from suspensionlab.physics.dynamic_lap_sim import DynamicVehicleParams
from suspensionlab.physics.suspension_aero_coupling import MultidimensionalAeroMap


def _request(vehicle: dict | None = None) -> dict:
    """The request the 14-DOF page sends by default (300 m, R80, corner 100-220 m, 5 m step)."""
    dist = [float(x) for x in np.arange(0.0, 305.0, 5.0)]
    curv = [1.0 / 80.0 if 100.0 <= d <= 220.0 else 0.0 for d in dist]
    body = {
        "distances": dist,
        "curvatures": curv,
        "elevations": [0.0] * len(dist),
        "bank_angles": [0.0] * len(dist),
        "solver_mode": "DYNAMIC_TRANSIENT_14DOF",
        "tire_model": "DYNAMIC",
    }
    if vehicle is not None:
        body["vehicle"] = vehicle
    return body


def _aero_map(params: DynamicVehicleParams):
    return params.aero_map


def _numeric_leaves(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _numeric_leaves(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _numeric_leaves(value, f"{path}[{i}]")
    elif isinstance(node, bool):
        return
    elif isinstance(node, (int, float)):
        yield path, float(node)


def _assert_same_numbers(before: dict, after: dict) -> int:
    left = dict(_numeric_leaves(before))
    right = dict(_numeric_leaves(after))
    assert set(left) == set(right), "the annotation added or removed a numeric field"
    for path, value in left.items():
        other = right[path]
        assert (math.isnan(value) and math.isnan(other)) or value == other, (
            f"{path} changed from {value!r} to {other!r}: a disclosure must not move a number"
        )
    return len(left)


def test_annotation_moves_no_number():
    """The disclosure writes warnings and a status; every number stays bit-identical."""
    params = _build_dynamic_vehicle_params(_build_vehicle(None), None, tire_model="DYNAMIC")
    payload = _solve_dynamic_lap_payload(_request())
    stripped = copy.deepcopy(payload)
    stripped["solver_warnings"] = []
    record = stripped.get("validity_record")
    if isinstance(record, dict):
        record["status"] = "SIMULATION_ESTIMATE"
        record["extrapolation_status"] = False
        record["warnings"] = []

    annotated = annotate_aero_envelope(copy.deepcopy(stripped), _aero_map(params), lap_time_s=payload.get("lap_time_s"))

    compared = _assert_same_numbers(stripped, annotated)
    # The guard must have watched the whole payload, not a corner of it: at least as many
    # numeric leaves as the telemetry carries on its own.
    telemetry_numbers = sum(len(v) for v in stripped["telemetry"].values() if isinstance(v, list))
    assert compared >= telemetry_numbers, f"only {compared} leaves compared, telemetry alone has {telemetry_numbers}"
    assert annotated["solver_warnings"], "the extrapolation warning is missing"
    assert annotated["validity_record"]["status"] == "EXTRAPOLATED"
    assert annotated["validity_record"]["extrapolation_status"] is True


def test_the_default_car_reports_its_extrapolation():
    """This car spends nearly the whole lap under the map's 20 mm floor and must say so."""
    payload = _solve_dynamic_lap_payload(_request())
    warnings = payload["solver_warnings"]
    extrapolated = [w for w in warnings if w.startswith("Aerodynamic model extrapolated")]
    assert extrapolated, f"no extrapolation warning in {warnings!r}"
    sentence = extrapolated[0]
    assert "20.0 mm" in sentence
    assert "of 964 samples" in sentence
    assert payload["validity_record"]["status"] == "EXTRAPOLATED"
    assert payload["validity_record"]["extrapolation_status"] is True


def test_the_floor_is_disclosed_not_removed():
    """The 5 mm floor stays; the payload says the channel sits on it."""
    payload = _solve_dynamic_lap_payload(_request())
    floor_notes = [w for w in payload["solver_warnings"] if w.startswith("Ride height is floored")]
    assert floor_notes, f"no floor note in {payload['solver_warnings']!r}"
    assert f"{SOLVER_RIDE_HEIGHT_FLOOR_MM:.1f} mm" in floor_notes[0]
    front = payload["telemetry"]["ride_height_front_mm"]
    on_floor = sum(1 for v in front if v <= SOLVER_RIDE_HEIGHT_FLOOR_MM + 1e-6)
    assert on_floor, "this fixture no longer touches the floor, so it cannot test the note about it"
    assert f"front {on_floor} of {len(front)}" in floor_notes[0]


def test_a_car_inside_the_envelope_is_not_labelled_extrapolated():
    """A car whose ride height stays above 20 mm keeps its status and gets no aero warning."""
    fsae = {
        "mass_props": {"total_mass": 300.0, "h_cog": 0.30, "wheelbase": 1.55,
                       "cog_dist_front": 0.47 * 1.55, "track_front": 1.20, "track_rear": 1.15},
        "suspension": {"k_spring_front": 135000.0, "k_spring_rear": 150000.0,
                       "ride_height_front": 43.0, "ride_height_rear": 45.0},
    }
    payload = _solve_dynamic_lap_payload(_request(vehicle=fsae))
    front = payload["telemetry"]["ride_height_front_mm"]
    # The envelope floor is the aero map's own, not a literal here: this is the same map
    # class the solver builds its aero from.
    envelope_floor_mm = MultidimensionalAeroMap.rh_min_mm
    assert min(front) > envelope_floor_mm, "this fixture is only meaningful while the car stays inside the envelope"
    assert not [w for w in payload["solver_warnings"] if w.startswith("Aerodynamic model extrapolated")]
    assert payload["validity_record"]["status"] == "SIMULATION_ESTIMATE"
    assert payload["validity_record"]["extrapolation_status"] is False
