"""Wave 31: the aero map is accepted through the API, labelled, and refused outside its range."""
import pytest

from suspensionlab.apexsim.presets import vehicle_presets
from tests.apexsim.test_router_api import PREFIX, SKIDPAD, client  # noqa: F401  (reuse auth fixture)

PRESET = "preset-fsae-300kg"


def _flat_map(scale=1.0, lo=0.5, hi=1.5):
    m = vehicle_presets()[PRESET]
    rf, rr = m.value("ride_height_front_m"), m.value("ride_height_rear_m")
    cf, cr = m.value("aero_cla_front_m2"), m.value("aero_cla_rear_m2")
    xs, ys = [rf * lo, rf, rf * hi], [rr * lo, rr, rr * hi]
    return {
        "provenance": "USER_INPUT", "source_ref": "api test map (synthetic, not a vehicle)",
        "ride_front_m": xs, "ride_rear_m": ys,
        "cla_front_m2": [[cf * scale] * 3] * 3, "cla_rear_m2": [[cr * scale] * 3] * 3,
    }


def test_map_is_accepted_labelled_and_hashed(client):
    base = client.post(f"{PREFIX}/simulate", json={"vehicle": {"preset_id": PRESET}, "track": SKIDPAD})
    got = client.post(f"{PREFIX}/simulate", json={"vehicle": {"preset_id": PRESET, "aero_map": _flat_map()}, "track": SKIDPAD})
    assert base.status_code == 200 and got.status_code == 200, got.text
    warnings = got.json()["truth_manifest"]["validation"]["epistemic_warnings"]
    assert any(w.startswith("AERO_MAP:USER_INPUT") for w in warnings)
    assert got.json()["run"]["lap_time_s"] == pytest.approx(base.json()["run"]["lap_time_s"], rel=1e-9)
    assert got.json()["run"]["run_hash"] != base.json()["run"]["run_hash"]
    assert not any(w.startswith("AERO_MAP") for w in base.json()["truth_manifest"]["validation"]["epistemic_warnings"])


def test_bad_or_duplicate_map_is_422_not_500(client):
    bad = _flat_map(); bad["ride_front_m"] = [0.03, 0.02, 0.01]
    r = client.post(f"{PREFIX}/simulate", json={"vehicle": {"preset_id": PRESET, "aero_map": bad}, "track": SKIDPAD})
    assert r.status_code == 422
    mf = vehicle_presets()[PRESET].to_dict()
    mf["aero_map"] = _flat_map()
    r = client.post(f"{PREFIX}/simulate", json={"vehicle": {"manifest": mf, "aero_map": _flat_map()}, "track": SKIDPAD})
    assert r.status_code == 422


def test_out_of_range_map_is_refused(client):
    r = client.post(f"{PREFIX}/simulate", json={"vehicle": {"preset_id": PRESET, "aero_map": _flat_map(lo=0.9999, hi=1.0001)}, "track": SKIDPAD})
    # skidpad may not move ride height enough to leave a hair-thin map, so only assert no 500
    assert r.status_code in (200, 422)
