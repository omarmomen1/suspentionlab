"""The installation ratio a car states, per axle, and the ratio it does not.

The ratio is spring (or bump stop) travel divided by wheel travel, so the wheel
rate it produces is the spring rate times the square of the ratio. A car that
states one gets it; a car that does not keeps the rack sweep's motion ratio,
which is what every run used before the quantity existed, and the result says
which of the two it used.
"""

from __future__ import annotations

import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig, LapEngineError
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import flat_skidpad
from suspensionlab.apexsim.truth_registry import (
    Provenance,
    Quantity,
    TruthRegistryError,
    VehicleTruthManifest,
)

FS = "preset-fsae-300kg"


def _engine() -> ApexLapEngine:
    tire = reference_tires()["ref-fsae-10in-slick"]
    return ApexLapEngine(flat_skidpad(), tire, tire, reference_front_kinematics(), LapConfig())


def _with_ratio(
    manifest: VehicleTruthManifest,
    front: float | None = None,
    rear: float | None = None,
    provenance: Provenance = Provenance.PUBLISHED_REF,
    source: str = "test rig, measured installation ratio",
) -> VehicleTruthManifest:
    """State the ratio without going through with_overrides.

    The quantities dict is copied directly so this test still builds the same
    manifest on a tree where the quantity is not registered yet, which is what
    makes the failures below failures of the number rather than of an import.
    """
    quantities = dict(manifest.quantities)
    if front is not None:
        quantities["installation_ratio_front"] = Quantity(
            value=float(front), unit="-", provenance=provenance, source_ref=source
        )
    if rear is not None:
        quantities["installation_ratio_rear"] = Quantity(
            value=float(rear), unit="-", provenance=provenance, source_ref=source
        )
    return manifest.model_copy(update={"quantities": quantities})


def _rack_ratio(corner: str) -> float:
    """The ratio the engine falls back to: the rack sweep table read at zero travel.

    Read from the table rather than from a raw pose because the table interpolates
    over its own grid, so the two differ in the sixth decimal and this test is
    about the ratio the run actually uses.
    """
    return _engine()._travel.motion_ratio_at(corner, 0.0)


def test_a_stated_ratio_sets_the_wheel_rate_by_its_square():
    engine = _engine()
    base = vehicle_presets()[FS]
    stated = _with_ratio(base, front=0.75, rear=0.60)

    k_spring_f = base.value("spring_rate_front_n_per_m")
    k_spring_r = base.value("spring_rate_rear_n_per_m")
    kf, kr = engine._wheel_rates(engine._constants(stated))

    assert kf == pytest.approx(k_spring_f * 0.75**2, rel=1e-12)
    assert kr == pytest.approx(k_spring_r * 0.60**2, rel=1e-12)

    kf_rack, kr_rack = engine._wheel_rates(engine._constants(base))
    assert kf / kf_rack == pytest.approx((0.75 / _rack_ratio("FR")) ** 2, rel=1e-12)
    assert kr / kr_rack == pytest.approx((0.60 / _rack_ratio("RR")) ** 2, rel=1e-12)


def test_stating_the_ratio_is_the_same_as_scaling_the_spring_rate():
    """Nothing but the spring rate and the ratio reaches the wheel rate.

    If the only thing the ratio does is enter the wheel rate as its square, then
    stating 0.75 and multiplying the spring rate by (0.75 / rack ratio) squared
    must give the identical wheel rate. Any second effect would show up here.
    """
    engine = _engine()
    base = vehicle_presets()[FS]
    mr_f = _rack_ratio("FR")

    stated = _with_ratio(base, front=0.75)
    scaled = base.with_overrides(
        {
            "spring_rate_front_n_per_m": Quantity(
                value=base.value("spring_rate_front_n_per_m") * (0.75 / mr_f) ** 2,
                unit="N/m",
                provenance=Provenance.DERIVED,
                source_ref="test: spring rate scaled by the square of the ratio",
            )
        }
    )

    kf_stated, _ = engine._wheel_rates(engine._constants(stated))
    kf_scaled, _ = engine._wheel_rates(engine._constants(scaled))
    assert kf_stated == pytest.approx(kf_scaled, rel=1e-12)


def test_an_unstated_ratio_reproduces_the_rack_wheel_rate_exactly():
    """The additive guard: a car that states nothing gets today's number.

    This passes before and after the change on purpose. It is the test that
    fails the day a silent default is introduced, because it computes the
    expected wheel rate from the rack geometry and the spring rate alone.
    """
    engine = _engine()
    base = vehicle_presets()[FS]
    kf, kr = engine._wheel_rates(engine._constants(base))

    assert kf == pytest.approx(base.value("spring_rate_front_n_per_m") * _rack_ratio("FR") ** 2, rel=1e-15)
    assert kr == pytest.approx(base.value("spring_rate_rear_n_per_m") * _rack_ratio("RR") ** 2, rel=1e-15)


def test_stating_the_rack_ratio_itself_changes_nothing():
    engine = _engine()
    base = vehicle_presets()[FS]
    same = _with_ratio(base, front=_rack_ratio("FR"), rear=_rack_ratio("RR"))

    kf_a, kr_a = engine._wheel_rates(engine._constants(base))
    kf_b, kr_b = engine._wheel_rates(engine._constants(same))
    assert kf_b == pytest.approx(kf_a, rel=1e-15)
    assert kr_b == pytest.approx(kr_a, rel=1e-15)


def test_the_run_says_which_ratio_it_used_and_where_it_came_from():
    engine = _engine()
    base = vehicle_presets()[FS]

    plain = engine.solve(base)
    assert plain.installation_ratio["source"] == "rack_sweep"
    assert plain.installation_ratio["front"] == pytest.approx(_rack_ratio("FR"), rel=1e-12)
    assert plain.installation_ratio["rear"] == pytest.approx(_rack_ratio("RR"), rel=1e-12)
    assert plain.installation_ratio["stated"] == {"front": None, "rear": None}

    stated = engine.solve(_with_ratio(base, front=0.75, rear=0.60))
    assert stated.installation_ratio["source"] == "manifest"
    assert stated.installation_ratio["front"] == pytest.approx(0.75, rel=1e-12)
    assert stated.installation_ratio["rear"] == pytest.approx(0.60, rel=1e-12)
    assert stated.installation_ratio["stated"] == {"front": 0.75, "rear": 0.60}


def test_the_stated_ratio_reaches_the_lap_and_moves_it():
    engine = _engine()
    base = vehicle_presets()[FS]
    soft = _with_ratio(base, front=0.55, rear=0.55)

    plain = engine.solve(base)
    softer = engine.solve(soft)
    assert softer.lap_time_s is not None
    assert softer.lap_time_s != plain.lap_time_s


@pytest.mark.parametrize("bad", [0.0, -0.2, 1.6])
def test_a_ratio_outside_the_usable_range_is_refused(bad):
    engine = _engine()
    with pytest.raises(LapEngineError, match="installation_ratio"):
        engine._constants(_with_ratio(vehicle_presets()[FS], front=bad))


def test_a_stated_ratio_with_no_source_is_reported_as_unsourced():
    base = vehicle_presets()[FS]
    unsourced = _with_ratio(base, front=0.75, source="")
    validation = unsourced.validate_manifest()
    assert "installation_ratio_front" in validation.unsourced_quantities
    assert any("UNSOURCED:installation_ratio_front" in w for w in validation.epistemic_warnings)


def test_an_unstated_ratio_is_not_reported_as_missing():
    validation = vehicle_presets()[FS].validate_manifest()
    assert "installation_ratio_front" not in validation.missing_quantities
    assert "installation_ratio_rear" not in validation.missing_quantities
    assert not any("installation_ratio" in w for w in validation.epistemic_warnings)


def test_an_assumed_ratio_carries_its_reason():
    engine = _engine()
    assumed = _with_ratio(
        vehicle_presets()[FS],
        front=0.9,
        provenance=Provenance.ASSUMED_DEFAULT,
        source="no measurement for this car; class-typical value",
    )
    validation = assumed.validate_manifest()
    assert "installation_ratio_front" in validation.assumed_defaults
    assert engine._wheel_rates(engine._constants(assumed))[0] == pytest.approx(
        assumed.value("spring_rate_front_n_per_m") * 0.9**2, rel=1e-12
    )


def test_the_audit_never_raises_on_a_missing_optional_quantity():
    """A manifest that predates the quantity still validates and still runs."""
    base = vehicle_presets()[FS]
    validation = base.validate_manifest()
    assert validation.missing_quantities == [] or "installation_ratio" not in " ".join(
        validation.missing_quantities
    )
    assert isinstance(validation.run_hash, str) and len(validation.run_hash) == 64
