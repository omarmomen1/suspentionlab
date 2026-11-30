import pytest
from pydantic import ValidationError

from suspensionlab.backend.services.apexsim_maps import (
    AeroMapRequest, TireLoadRequest, evaluate_aero_map, evaluate_tire_load_sensitivity)

MAP = {"source": "unit-test map", "source_kind": "USER_SUPPLIED", "front_rh_mm": [20, 40], "rear_rh_mm": [30, 50],
       "cl": [[3.0, 3.4], [2.6, 3.0]], "cd": [[1.0, 1.1], [0.9, 1.0]], "front_balance_pct": [[44, 46], [42, 44]]}


def _aero(points, **kw):
    return evaluate_aero_map(AeroMapRequest(aero_map=MAP, points=points, **kw))


def test_exact_grid_point_and_bilinear_centre():
    r = _aero([{"front_rh_mm": 20, "rear_rh_mm": 30}, {"front_rh_mm": 30, "rear_rh_mm": 40}])["points"]
    assert r[0]["cl"] == 3.0 and r[1]["cl"] == pytest.approx(3.0) and r[1]["front_balance_pct"] == pytest.approx(44)
    assert r[0]["dcl_per_mm_rear"] == pytest.approx(0.02)


def test_out_of_map_refused_not_extrapolated():
    r = _aero([{"front_rh_mm": 10, "rear_rh_mm": 30}])
    assert r["points"][0]["status"] == "OUT_OF_MAP" and "cl" not in r["points"][0]


def test_downforce_needs_speed_and_area_and_lap_time_not_invented():
    r = _aero([{"front_rh_mm": 20, "rear_rh_mm": 30, "speed_mps": 50}], reference_area_m2=1.0)
    assert r["points"][0]["downforce_n"] == pytest.approx(0.5 * 1.225 * 2500 * 3.0)
    assert r["lap_time_effect"].startswith("NOT_COMPUTED")
    assert "downforce_n" not in _aero([{"front_rh_mm": 20, "rear_rh_mm": 30, "speed_mps": 50}])["points"][0]


def test_bad_maps_rejected():
    with pytest.raises(ValidationError):
        AeroMapRequest(aero_map={**MAP, "cl": [[1, 2]]}, points=[{"front_rh_mm": 20, "rear_rh_mm": 30}])
    with pytest.raises(ValidationError):
        AeroMapRequest(aero_map={**MAP, "front_rh_mm": [40, 20]}, points=[{"front_rh_mm": 20, "rear_rh_mm": 30}])
    with pytest.raises(ValidationError):
        AeroMapRequest(aero_map={**MAP, "source": ""}, points=[{"front_rh_mm": 20, "rear_rh_mm": 30}])


CURVE = [{"fz_n": 500, "mu": 1.8}, {"fz_n": 1500, "mu": 1.5}, {"fz_n": 3000, "mu": 1.2}]


def _tire(**kw):
    d = dict(source="unit curve", source_kind="TIRE_TEST", curve=CURVE, static_wheel_load_n=1500, load_transfers_n=[0, 500])
    d.update(kw)
    return evaluate_tire_load_sensitivity(TireLoadRequest(**d))


def test_no_transfer_no_loss_and_loss_grows_with_transfer():
    rows = _tire()["rows"]
    assert rows[0]["capacity_loss_pct"] == pytest.approx(0)
    assert rows[1]["capacity_loss_pct"] > 0
    assert rows[1]["axle_capacity_n"] < rows[1]["capacity_if_load_insensitive_n"]


def test_flat_curve_has_zero_loss():
    flat = [{"fz_n": 500, "mu": 1.5}, {"fz_n": 3000, "mu": 1.5}]
    assert _tire(curve=flat)["rows"][1]["capacity_loss_pct"] == pytest.approx(0)


def test_out_of_curve_and_invalid_transfer():
    assert _tire(static_wheel_load_n=4000)["status"] == "STATIC_LOAD_OUT_OF_CURVE"
    rows = _tire(load_transfers_n=[1400, 1500, -1])["rows"]
    assert rows[0]["status"] == "OUT_OF_CURVE" and rows[1]["status"] == "INVALID_TRANSFER" and rows[2]["status"] == "INVALID_TRANSFER"


def test_responses_are_labelled_standalone():
    from suspensionlab.backend.services import apexsim_maps as m
    r = m.evaluate_tire_load_sensitivity(m.TireLoadRequest(
        source="unit test", source_kind="USER_SUPPLIED",
        curve=[m.TirePoint(fz_n=500, mu=1.6), m.TirePoint(fz_n=1500, mu=1.4)],
        static_wheel_load_n=1000, load_transfers_n=[100]))
    assert r["model"].startswith("STANDALONE_CALCULATOR")
