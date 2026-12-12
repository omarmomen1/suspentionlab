"""run_hash identifies a run, not the car.

The audit that found this reported one hash, b72574d1, for Spa, Monza, the skidpad and four
different solver builds. These tests pin the three properties a run identifier needs: the same
inputs give the same hash twice, a different track gives a different hash, a different engine
configuration gives a different hash, and the hash is never simply the manifest's.
"""
import copy

import pytest

from suspensionlab.apexsim import run_fingerprint
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

PRESET = "preset-gt3-1300kg"


def _manifest():
    return vehicle_presets()[PRESET]


def _engine(track_key="ref-flat-skidpad-40m", *, config=None, front_tire=None, rack=None):
    tracks, tires = reference_tracks(), reference_tires()
    manifest = _manifest()
    return ApexLapEngine(
        tracks[track_key],
        tires[front_tire or manifest.tire_front_id],
        tires[manifest.tire_rear_id],
        rack or reference_front_kinematics(),
        config or LapConfig(),
    )


def _run(track_key="ref-flat-skidpad-40m", **kwargs):
    engine = _engine(track_key, **kwargs)
    return engine, engine.solve(_manifest())


def test_the_same_car_track_and_engine_give_the_same_hash_twice():
    _, first = _run()
    _, second = _run()
    assert first.run_hash == second.run_hash
    # and a fresh engine object, built from fresh objects, still agrees
    assert first.run_hash == _engine().run_hash(_manifest())


def test_the_same_car_on_two_tracks_gives_two_hashes():
    _, skidpad = _run("ref-flat-skidpad-40m")
    _, monza = _run("ref-monza-gp")
    assert skidpad.run_hash != monza.run_hash


def test_the_same_car_and_track_on_two_engine_configurations_gives_two_hashes():
    _, default = _run()
    _, coarse = _run(config=LapConfig(bisection_iterations=8))
    assert default.run_hash != coarse.run_hash


def test_two_tyre_models_give_two_hashes():
    _, gt3 = _run()
    _, fsae = _run(front_tire="ref-fsae-10in-slick")
    assert gt3.run_hash != fsae.run_hash


def test_two_rack_sweeps_give_two_hashes():
    rack = copy.deepcopy(reference_front_kinematics())
    rack.camber_static_rad = rack.camber_static_rad + 0.005
    _, reference = _run()
    _, altered = _run(rack=rack)
    assert reference.run_hash != altered.run_hash


def test_run_hash_is_never_the_manifest_hash():
    manifest = _manifest()
    _, result = _run()
    assert result.manifest_run_hash == manifest.run_hash()
    assert result.run_hash != result.manifest_run_hash
    assert result.run_hash != manifest.run_hash()
    # the contract carries both, so a stored result names the car and the run separately
    contract = result.to_contract_dict()
    assert contract["run_hash"] == result.run_hash
    assert contract["manifest_run_hash"] == manifest.run_hash()


def test_the_solver_revision_is_part_of_the_fingerprint(monkeypatch):
    _, before = _run()
    monkeypatch.setattr(run_fingerprint, "SOLVER_REVISION", run_fingerprint.SOLVER_REVISION + 1)
    _, after = _run()
    assert before.run_hash != after.run_hash


def test_the_payload_names_every_input_a_run_depends_on():
    engine, result = _run("ref-monza-gp")
    payload = run_fingerprint.run_fingerprint_payload(
        _manifest(), engine.track, engine.tire_front, engine.tire_rear, engine.rack, engine.config
    )
    assert payload["track"]["name"] == engine.track.name
    assert payload["track"]["node_count"] == engine.track.node_count
    assert payload["tire_front"]["tire_id"] == engine.tire_front.tire_id
    assert payload["tire_rear"]["tire_id"] == engine.tire_rear.tire_id
    assert payload["kinematics"]["source_ref"] == engine.rack.source_ref
    assert payload["engine"]["config"]["bisection_iterations"] == engine.config.bisection_iterations
    assert payload["engine"]["version"]
    # where the source is readable the hash covers the code as well as the settings
    if run_fingerprint.source_digest() is None:
        assert payload["engine"]["source_sha256"] is None
        assert any("RUN_HASH_NO_SOURCE" in w for w in result.solver_warnings)
    else:
        assert len(payload["engine"]["source_sha256"]) == 64


def test_a_relabelled_manifest_is_a_different_run():
    """Provenance is part of the manifest fingerprint, so a relabelled car is a different run."""
    manifest = _manifest()
    quantity = manifest.quantities["mass_kg"]
    relabelled = manifest.with_overrides({"mass_kg": quantity.model_copy(update={"source_ref": "a-different-source"})})
    engine = _engine()
    assert engine.run_hash(manifest) != engine.run_hash(relabelled)
