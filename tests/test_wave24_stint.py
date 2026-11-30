import pytest
from pydantic import ValidationError

from suspensionlab.backend.services.stint_plan import StintRequest, build_stint_plan

C = {"name": "M", "deg_s_per_lap": 0.06, "source": "unit", "source_kind": "USER_SUPPLIED"}


def _p(**kw):
    d = dict(laps=30, base_lap_s=100.0, start_fuel_kg=100, burn_kg_per_lap=3.0, fuel_s_per_kg=0.03,
             fuel_source="unit", fuel_source_kind="USER_SUPPLIED", pit_loss_s=22, compounds=[C])
    d.update(kw)
    return build_stint_plan(StintRequest(**d))


def test_net_trend_is_deg_minus_fuel_gain():
    laps = _p()["curves"][0]["laps"]
    assert laps[1]["lap_s"] - laps[0]["lap_s"] == pytest.approx(0.06 - 0.03 * 3.0)
    assert laps[0]["lap_s"] == pytest.approx(100 + 0.03 * 100)


def test_pit_stop_only_when_it_pays():
    assert _p(pit_loss_s=120)["best_one_stop"]["stops_worth_it"] is False
    heavy = _p(compounds=[{**C, "deg_s_per_lap": 0.5}], pit_loss_s=5)["best_one_stop"]
    assert heavy["stops_worth_it"] and 1 <= heavy["stop_after_lap"] < 30


def test_band_only_when_supplied_and_fuel_must_cover():
    assert "lap_s_low" not in _p()["curves"][0]["laps"][0]
    band = _p(compounds=[{**C, "deg_s_per_lap_low": 0.04, "deg_s_per_lap_high": 0.08}])["curves"][0]["laps"][5]
    assert band["lap_s_low"] < band["lap_s"] < band["lap_s_high"]
    with pytest.raises(ValidationError):
        _p(start_fuel_kg=10)
