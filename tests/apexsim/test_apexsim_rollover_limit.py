"""ApexSim must not predict cornering past the point where the car rolls over.

The reference is the rigid-body threshold, taken as moments about the outer
contact patches of the narrower track. The overturning moment is ``m * a_y * h``
and the restoring moment is ``(W + D) * t / 2``, with ``W`` the vertical load the
tyres already carry and ``D`` the downforce at that node and speed, so

    a_y = t / (2 h) * (W + D) / m

With no downforce that collapses to the familiar ``a_y / g = t / (2 h)``. For the
NHTSA-measured 1998 Honda Civic (track 1.471 / 1.468 m, CG height 0.513 m) it is
1.4308 g, which agrees with the static stability factor 1.431 measured on the
same car.

Every number below is hand-derived from those published figures or from the
preset's own declared quantities. None of them is read off a solver run.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import AIR_DENSITY, elevation_circuit, flat_skidpad
from suspensionlab.apexsim.truth_registry import Provenance, Quantity

G = 9.81
CIVIC_TRACK_F = 1.471
CIVIC_TRACK_R = 1.468
CIVIC_CG_H = 0.513
CIVIC_MASS = 1143.8
#: the Civic's own measured static stability factor, from the same NHTSA entry
CIVIC_SSF = 1.431


def _civic(**over) -> dict:
    c = {"mass": CIVIC_MASS, "track_f": CIVIC_TRACK_F, "track_r": CIVIC_TRACK_R, "h": CIVIC_CG_H}
    c.update(over)
    return c


def _static_limit_g(c: dict) -> float:
    """t / (2 h) on the narrower track: the threshold with no downforce."""
    return min(c["track_f"], c["track_r"]) / (2.0 * c["h"])


def _tall(manifest, cg_height_m: float):
    """The same car with its CG raised, which lowers the threshold the tyres can reach."""
    return manifest.with_overrides(
        {
            "cg_height_m": Quantity(
                value=cg_height_m,
                unit="m",
                provenance=Provenance.ASSUMED_DEFAULT,
                source_ref="test: CG raised to reach the rollover threshold",
            )
        }
    )


def _skidpad_threshold_g(manifest, static_g: float, radius: float = 40.0) -> float:
    """The aero-aware threshold a constant-radius skidpad settles on, hand-derived.

    a_y = static_g * (g + D/m) with D = 0.5 rho v^2 cla and v^2 = a_y * R, so
    a_y / g = static_g / (1 - static_g * 0.5 rho cla R / m). No solver output enters.
    """
    q = manifest.quantities
    cla = q["aero_cla_front_m2"].value + q["aero_cla_rear_m2"].value
    mass = q["mass_kg"].value
    return static_g / (1.0 - static_g * 0.5 * AIR_DENSITY * cla * radius / mass)


def _preset_geometry(manifest) -> dict:
    q = manifest.quantities
    return {
        "mass": q["mass_kg"].value,
        "track_f": q["track_width_front_m"].value,
        "track_r": q["track_width_rear_m"].value,
        "h": q["cg_height_m"].value,
    }


def test_the_static_threshold_is_the_civic_static_stability_factor(fsae_engine):
    limit_g = fsae_engine._rollover_limit(_civic(), G, 0.0, 0.0, 0.0) / G
    assert limit_g == pytest.approx(_static_limit_g(_civic()), rel=1e-12)
    assert limit_g == pytest.approx(CIVIC_SSF, abs=5e-4)


def test_downforce_raises_the_threshold_by_the_load_it_adds(fsae_engine):
    """The threshold is (W + D) / W times the static one, to the last bit."""
    speed, cla_f, cla_r = 40.0, 1.2, 1.6
    assert fsae_engine.config.rho == pytest.approx(AIR_DENSITY, rel=1e-12)
    downforce = 0.5 * AIR_DENSITY * speed * speed * (cla_f + cla_r)
    weight = CIVIC_MASS * G
    expected_g = _static_limit_g(_civic()) * (weight + downforce) / weight
    got_g = fsae_engine._rollover_limit(_civic(), G, speed, cla_f, cla_r) / G
    assert got_g == pytest.approx(expected_g, rel=1e-12)
    assert got_g > _static_limit_g(_civic())


def test_a_high_cg_car_is_capped_at_its_threshold_and_the_run_says_so(fsae_manifest, fsae_engine):
    """Raise the CG until the tyres could hold more than the threshold: the cap must bind.

    At 0.60 m the static threshold is 1.15 / (2 x 0.60) = 0.958 g, well under the
    grip this car has at skidpad speed, so the corner is limited by rollover and
    the run has to say so rather than report a lateral g the car cannot hold.
    """
    tall = _tall(fsae_manifest, 0.60)
    capped = fsae_engine.solve(tall)
    base = fsae_engine.solve(fsae_manifest)
    static_g = _static_limit_g(_preset_geometry(tall))
    expected_g = _skidpad_threshold_g(tall, static_g)

    assert static_g == pytest.approx(1.15 / 1.20, rel=1e-12)
    assert expected_g > static_g  # downforce raises the threshold it settles on
    assert capped.peak_lat_g == pytest.approx(expected_g, rel=1e-3)  # the pass loop closes to 1e-3
    assert capped.peak_lat_g < base.peak_lat_g
    assert any(w.startswith("LATERAL_G_LIMIT") for w in capped.solver_warnings)
    assert not any(w.startswith("LATERAL_G_LIMIT") for w in base.solver_warnings)
    # a car that cannot hold the corner must not be reported as quick as one that can
    assert capped.lap_time_s > base.lap_time_s


def test_the_cap_binds_the_solver_and_not_only_the_reported_number(fsae_manifest, fsae_engine):
    """The achieved lateral acceleration itself is limited, not just the load transfer."""
    tall = _tall(fsae_manifest, 0.60)
    result = fsae_engine.solve(tall)
    static_g = _static_limit_g(_preset_geometry(tall))
    lat_g = np.abs(result.lat_g)
    loads = result.corner_loads.sum(axis=0)
    threshold = static_g * loads / (_preset_geometry(tall)["mass"] * G)
    # no node is reported above the threshold its own vertical load supports
    assert np.all(lat_g <= threshold * (1.0 + 1e-3))
    # and on a constant-radius skidpad every node sits at that threshold
    assert lat_g.min() == pytest.approx(lat_g.max(), rel=1e-3)


def test_a_winged_car_passes_its_static_threshold_without_rolling_over(fsae_manifest, circuit_engine):
    """Why the static threshold alone would be wrong, and why the presets do not move.

    The FSAE preset pulls more than its static t / (2 h) on the reference circuit,
    and does so on four wheels: at those nodes its downforce has raised the load the
    tyres carry above what the static threshold assumes. A cap that ignored the
    downforce would cut the car's cornering speed by a fifth and publish a lap time
    no such car would run.
    """
    result = circuit_engine.solve(fsae_manifest)
    static_g = _static_limit_g(_preset_geometry(fsae_manifest))
    assert result.peak_lat_g > static_g
    assert not any(w.startswith("LATERAL_G_LIMIT") for w in result.solver_warnings)
    loads = result.corner_loads.sum(axis=0)
    threshold = static_g * loads / (_preset_geometry(fsae_manifest)["mass"] * G)
    assert np.abs(result.lat_g).max() < float(threshold[np.argmax(np.abs(result.lat_g))])


def test_the_reference_presets_never_reach_their_threshold():
    """The cap must not fire on any published preset: those numbers are published."""
    tires = reference_tires()
    rack = reference_front_kinematics()
    for preset_id, manifest in sorted(vehicle_presets().items()):
        geometry = _preset_geometry(manifest)
        static_g = _static_limit_g(geometry)
        for track in (flat_skidpad(), elevation_circuit()):
            engine = ApexLapEngine(track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id], rack, LapConfig())
            result = engine.solve(manifest)
            assert not any(w.startswith("LATERAL_G_LIMIT") for w in result.solver_warnings), preset_id
            lat_g = np.abs(result.lat_g)
            loads = result.corner_loads.sum(axis=0)
            threshold = static_g * loads / (geometry["mass"] * G)
            assert np.all(lat_g < threshold + 1e-9), preset_id


def test_the_ggv_envelope_is_capped_too_and_says_so(fsae_manifest, fsae_engine):
    """The G-G plot is a second surface over the same limit; it must not exceed it either."""
    tall = _tall(fsae_manifest, 0.60)
    static_g = _static_limit_g(_preset_geometry(tall))
    envelope = fsae_engine.compute_ggv_envelope(tall)
    base = fsae_engine.compute_ggv_envelope(fsae_manifest)

    assert envelope["rollover_limited"] is True
    assert base["rollover_limited"] is False
    # at the lowest sweep speed the cap is the static threshold times (W + D) / W, hand-derived
    q = tall.quantities
    cla = q["aero_cla_front_m2"].value + q["aero_cla_rear_m2"].value
    v = envelope["speed_ms"][0]
    downforce = 0.5 * AIR_DENSITY * v * v * cla
    assert envelope["max_lat_g"][0] == pytest.approx(static_g * (1.0 + downforce / (q["mass_kg"].value * G)), rel=1e-3)
    assert max(envelope["max_lat_g"]) < max(base["max_lat_g"])
