"""The manifest's spring rate has one axis, and both consumers convert the same way.

The manifest authors its spring and damper rates at the spring seat. ``lap_engine``
converted them with the motion ratio squared; ``conservation.run_vehicle_damper_pulse_check``
used the same numbers as rates at the wheel. On ``preset-gt3-1300kg`` that put the engine at
104501 N/m front and the conservation check at 300000 N/m, a factor of 2.871.

These tests hold the two consumers to one function, ``spring_axis.at_the_wheel``, so the axis
lives in one place and the two cannot disagree again. They do not pin which axis it is: the
last test flips it and shows both consumers following.
"""

import pytest

from suspensionlab.apexsim import spring_axis
from suspensionlab.apexsim.conservation import run_vehicle_damper_pulse_check
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import flat_skidpad
from suspensionlab.apexsim.truth_registry import Provenance, Quantity

PRESET = "preset-gt3-1300kg"

RATE_KEYS = (
    "spring_rate_front_n_per_m",
    "spring_rate_rear_n_per_m",
    "damper_bump_front_n_s_per_m",
    "damper_rebound_front_n_s_per_m",
    "damper_bump_rear_n_s_per_m",
    "damper_rebound_rear_n_s_per_m",
)

FRONT_KEYS = RATE_KEYS[0:2] + RATE_KEYS[2:4]
REAR_KEYS = RATE_KEYS[0:1] + RATE_KEYS[1:2] + RATE_KEYS[4:6]


@pytest.fixture(scope="module")
def car():
    manifest = vehicle_presets()[PRESET]
    tires = reference_tires()
    rack = reference_front_kinematics()
    engine = ApexLapEngine(
        flat_skidpad(), tires[manifest.tire_front_id], tires[manifest.tire_rear_id], rack, LapConfig()
    )
    return manifest, engine


def _manifest_with(manifest, values):
    overrides = {}
    for name, value in values.items():
        base = manifest.require(name)
        overrides[name] = Quantity(
            value=float(value),
            unit=base.unit,
            provenance=Provenance.USER_INPUT,
            source_ref="already at the wheel for this test",
            uncertainty_abs=base.uncertainty_abs,
            uncertainty_rel=base.uncertainty_rel,
        )
    return manifest.with_overrides(overrides)


def test_the_declared_conversion_is_the_motion_ratio_squared_under_the_seat_axis(car):
    if spring_axis.MANIFEST_SPRING_RATE_AXIS != "seat":
        pytest.skip("the axis is currently declared as a rate at the wheel")
    manifest, engine = car
    rate = float(manifest.value("spring_rate_front_n_per_m"))
    ratio = engine.static_motion_ratios()[0]
    assert spring_axis.at_the_wheel(rate, ratio) == rate * ratio * ratio
    assert spring_axis.at_the_wheel(rate, 1.0) == rate


def test_an_unknown_axis_is_refused_rather_than_guessed(monkeypatch):
    monkeypatch.setattr(spring_axis, "MANIFEST_SPRING_RATE_AXIS", "seat-ish")
    with pytest.raises(ValueError, match="must be 'seat' or 'wheel'"):
        spring_axis.at_the_wheel(30000.0, 0.59)


def test_the_lap_engine_takes_its_wheel_rate_from_the_one_conversion(car):
    manifest, engine = car
    constants = engine._constants(manifest)
    mr_f, mr_r = engine.static_motion_ratios()
    assert engine._wheel_rates(constants) == (
        spring_axis.at_the_wheel(float(manifest.value("spring_rate_front_n_per_m")), mr_f),
        spring_axis.at_the_wheel(float(manifest.value("spring_rate_rear_n_per_m")), mr_r),
    )


def test_the_conservation_check_applies_the_same_conversion_to_every_rate_it_reads(car):
    manifest, engine = car
    mr_f, mr_r = engine.static_motion_ratios()
    ratios = {"front": mr_f, "rear": mr_r}
    front = {name: ratios["front"] for name in FRONT_KEYS}
    rear = {name: ratios["rear"] for name in REAR_KEYS}
    per_key_ratio = {}
    for name in RATE_KEYS:
        per_key_ratio[name] = ratios["front"] if "front" in name else ratios["rear"]

    converted = {
        name: spring_axis.at_the_wheel(float(manifest.value(name)), per_key_ratio[name])
        for name in RATE_KEYS
    }
    already_at_the_wheel = _manifest_with(manifest, converted)

    from_manifest = run_vehicle_damper_pulse_check(
        manifest, motion_ratio_front=mr_f, motion_ratio_rear=mr_r
    )
    from_wheel_rates = run_vehicle_damper_pulse_check(
        already_at_the_wheel, motion_ratio_front=1.0, motion_ratio_rear=1.0
    )
    assert from_manifest == from_wheel_rates


def test_the_check_refuses_to_run_without_saying_which_axis_the_car_is_on(car):
    manifest, _engine = car
    with pytest.raises(ValueError, match="motion_ratio_front"):
        run_vehicle_damper_pulse_check(manifest)


def test_flipping_the_axis_moves_both_consumers_together(car, monkeypatch):
    """Whichever reading is chosen, the engine and the check follow the same flag."""
    manifest, engine = car
    constants = engine._constants(manifest)
    mr_f, mr_r = engine.static_motion_ratios()

    seat = (
        engine._wheel_rates(constants),
        run_vehicle_damper_pulse_check(manifest, motion_ratio_front=mr_f, motion_ratio_rear=mr_r),
    )
    monkeypatch.setattr(spring_axis, "MANIFEST_SPRING_RATE_AXIS", "wheel")
    wheel = (
        engine._wheel_rates(constants),
        run_vehicle_damper_pulse_check(manifest, motion_ratio_front=mr_f, motion_ratio_rear=mr_r),
    )

    assert wheel[0] == (
        float(manifest.value("spring_rate_front_n_per_m")),
        float(manifest.value("spring_rate_rear_n_per_m")),
    )
    assert wheel[0] != seat[0]
    assert wheel[1] == run_vehicle_damper_pulse_check(
        manifest, motion_ratio_front=1.0, motion_ratio_rear=1.0
    )
    assert wheel[1] != seat[1]
