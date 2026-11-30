"""Wave 27: optional ride-height aero map. Defaults are guarded by the golden test."""
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig, LapEngineError
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import elevation_circuit, flat_skidpad
from suspensionlab.apexsim.truth_registry import AeroMapSpec, Provenance


def _engine(manifest, track):
    tires = reference_tires()
    return ApexLapEngine(track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id],
                         reference_front_kinematics(), LapConfig())


def _map(manifest, scale_fn, lo=0.5, hi=1.5):
    rf, rr = manifest.value("ride_height_front_m"), manifest.value("ride_height_rear_m")
    cf, cr = manifest.value("aero_cla_front_m2"), manifest.value("aero_cla_rear_m2")
    xs = [rf * lo, rf, rf * hi]
    ys = [rr * lo, rr, rr * hi]
    return AeroMapSpec(
        provenance=Provenance.USER_INPUT, source_ref="unit-test map (synthetic, not a vehicle)",
        ride_front_m=xs, ride_rear_m=ys,
        cla_front_m2=[[cf * scale_fn(x / rf, y / rr) for y in ys] for x in xs],
        cla_rear_m2=[[cr * scale_fn(x / rf, y / rr) for y in ys] for x in xs],
    )


@pytest.fixture(scope="module")
def base():
    return vehicle_presets()["preset-gt3-1300kg"]


def test_no_map_hash_has_no_aero_key(base):
    assert base.aero_map is None
    assert "aero_map" not in base.to_dict()


def test_flat_map_reproduces_defaults(base):
    track = flat_skidpad()
    ref = _engine(base, track).solve(base)
    m = base.model_copy(update={"aero_map": _map(base, lambda a, b: 1.0)})
    got = _engine(m, track).solve(m)
    assert got.lap_time_s == pytest.approx(ref.lap_time_s, rel=1e-9)
    assert got.aero_balance_front == pytest.approx(ref.aero_balance_front, rel=1e-12)
    assert got.run_hash != ref.run_hash  # a map is a different run, never silently the same


def test_map_changes_hash_and_is_labelled(base):
    m = base.model_copy(update={"aero_map": _map(base, lambda a, b: 1.0)})
    v = m.validate_manifest()
    assert any(w.startswith("AERO_MAP:USER_INPUT") for w in v.epistemic_warnings)
    m2 = base.model_copy(update={"aero_map": _map(base, lambda a, b: 1.0 + 0.0 * a).model_copy(update={"source_ref": "other source"})})
    assert m.run_hash() != m2.run_hash()


def test_more_downforce_off_the_map_means_faster_direction_only(base):
    track = flat_skidpad()
    ref = _engine(base, track).solve(base)
    m = base.model_copy(update={"aero_map": _map(base, lambda a, b: 1.10)})
    up = _engine(m, track).solve(m)
    assert up.lap_time_s < ref.lap_time_s


def test_out_of_map_is_refused_not_extrapolated(base):
    track = elevation_circuit()
    m = base.model_copy(update={"aero_map": _map(base, lambda a, b: 1.0, lo=0.9999, hi=1.0001)})
    # static ride height sits on the map edge range; any travel leaves it
    with pytest.raises(LapEngineError):
        _engine(m, track).solve(m)


def test_bad_map_shapes_rejected(base):
    with pytest.raises(ValueError):
        AeroMapSpec(provenance=Provenance.USER_INPUT, source_ref="x y z", ride_front_m=[0.03, 0.02],
                    ride_rear_m=[0.03, 0.04], cla_front_m2=[[1, 1], [1, 1]], cla_rear_m2=[[1, 1], [1, 1]])
    with pytest.raises(ValueError):
        AeroMapSpec(provenance=Provenance.USER_INPUT, source_ref="x y z", ride_front_m=[0.02, 0.03],
                    ride_rear_m=[0.03, 0.04], cla_front_m2=[[1, 1]], cla_rear_m2=[[1, 1], [1, 1]])
