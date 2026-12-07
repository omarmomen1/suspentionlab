"""Every number that crosses a boundary has to arrive in the unit it claims.

This repo has been bitten by exactly this twice: a suspension travel column named ``_m``
that held centimetres, and force tables that were read as kilonewtons. Both survived
because nothing checked a number against a plausible magnitude in the unit it declared.

``truth_registry.SI_UNITS`` already names the SI unit for every quantity a vehicle
manifest carries, but nothing compares a ``Quantity`` against it: a quantity can be
declared in millimetres and the registry will not object. The checks below close that
gap at the level where the values are actually shipped, the reference presets, and add
magnitude ranges wide enough that only a unit error can breach them.

Nothing here needs a dataset. The expected values are the registry's own table and the
hand-computed statics of one synthetic car.
"""
from __future__ import annotations

import pytest

from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.truth_registry import SI_UNITS
from suspensionlab.physics import lap_sim as ls

# Plausible SI ranges for the quantities a vehicle preset carries. They are deliberately
# wide: a value outside them is a unit or scale error, not a modelling disagreement.
# name -> (low, high)
SI_RANGES = {
    "mass_kg": (150.0, 2500.0),
    "unsprung_mass_kg": (10.0, 400.0),
    "wheelbase_m": (1.0, 4.0),
    "cg_height_m": (0.10, 0.90),
    "track_width_front_m": (0.8, 2.2),
    "track_width_rear_m": (0.8, 2.2),
    "weight_dist_front": (0.30, 0.70),
    "tire_radius_front_m": (0.15, 0.45),
    "tire_radius_rear_m": (0.15, 0.45),
    "spring_rate_front_n_per_m": (1.0e4, 1.0e6),
    "spring_rate_rear_n_per_m": (1.0e4, 1.0e6),
    "roll_stiffness_front_nm_per_rad": (1.0e2, 1.0e5),
    "roll_stiffness_rear_nm_per_rad": (1.0e2, 1.0e5),
    "aero_cla_front_m2": (0.0, 8.0),
    "aero_cla_rear_m2": (0.0, 8.0),
    "aero_cda_m2": (0.2, 4.0),
    "engine_power_w": (1.0e3, 1.0e6),
    "brake_force_max_n": (1.0e2, 1.0e5),
    "drive_force_max_n": (1.0e2, 1.0e5),
}

PRESETS = vehicle_presets()
PRESET_IDS = sorted(PRESETS)


def test_every_preset_quantity_is_named_in_the_si_registry():
    for vehicle_id in PRESET_IDS:
        unknown = sorted(set(PRESETS[vehicle_id].quantities) - set(SI_UNITS))
        assert not unknown, (
            f"{vehicle_id} carries quantities the SI registry does not name: {unknown}. "
            "Add the unit to SI_UNITS before shipping the value."
        )


def test_every_preset_quantity_is_declared_in_its_si_unit():
    mismatches = []
    for vehicle_id in PRESET_IDS:
        for name, quantity in PRESETS[vehicle_id].quantities.items():
            expected = SI_UNITS.get(name)
            if expected is not None and quantity.unit != expected:
                mismatches.append(f"{vehicle_id}.{name} is in {quantity.unit!r}, registry says {expected!r}")
    assert not mismatches, "quantities are not in the unit the registry names:\n  " + "\n  ".join(mismatches)


@pytest.mark.parametrize("vehicle_id", PRESET_IDS)
def test_preset_magnitudes_are_physical_in_the_unit_they_declare(vehicle_id):
    out_of_range = []
    for name, quantity in PRESETS[vehicle_id].quantities.items():
        bounds = SI_RANGES.get(name)
        if bounds is None:
            continue
        low, high = bounds
        if not (low <= quantity.value <= high):
            out_of_range.append(f"{name} = {quantity.value:g} {quantity.unit}, expected {low:g} to {high:g}")
    assert not out_of_range, (
        f"{vehicle_id} has values outside any plausible SI range, which is a unit or scale error:\n  "
        + "\n  ".join(out_of_range)
    )


@pytest.mark.parametrize("vehicle_id", PRESET_IDS)
def test_unsprung_mass_is_a_fraction_of_the_car(vehicle_id):
    q = PRESETS[vehicle_id].quantities
    ratio = q["unsprung_mass_kg"].value / q["mass_kg"].value
    assert 0.02 < ratio < 0.30, (
        f"{vehicle_id}: unsprung mass is {ratio:.1%} of the car, which is not a car's unsprung fraction"
    )


@pytest.mark.parametrize("vehicle_id", PRESET_IDS)
def test_reference_presets_carry_no_friction_scale(vehicle_id):
    """A friction scale other than 1.0 on a reference preset is an unrecorded calibration."""
    q = PRESETS[vehicle_id].quantities
    for name in ("tire_mu_scale_front", "tire_mu_scale_rear"):
        assert q[name].value == 1.0, (
            f"{vehicle_id}.{name} is {q[name].value:g}. A reference preset that scales grip is fitting "
            "the model to something, and the source_ref has to say what before the value ships."
        )


def test_wheel_loads_are_newtons():
    """Corner loads are newtons: a kN/N mix-up shows up as a factor of 1000 here."""
    mass_kg, g = 1200.0, 9.81
    mp = ls.MassProperties(
        total_mass=mass_kg,
        h_cog=0.52,
        wheelbase=2.60,
        cog_dist_front=1.04,
        track_front=1.50,
        track_rear=1.50,
    )
    vehicle = ls.LapSimVehicle(mass_props=mp)
    loads = vehicle.wheel_loads(0.0, 0.0, 0.0)
    total = sum(loads)
    assert total == pytest.approx(mass_kg * g, rel=1e-9), (
        f"corner loads total {total:.1f}; {mass_kg:g} kg weighs {mass_kg * g:.1f} N, "
        f"so a total near {mass_kg * g / 1000:.2f} would be kilonewtons"
    )
    assert all(0.0 < load < 3.0e4 for load in loads), f"corner loads are not plausible newtons: {loads}"


@pytest.mark.parametrize("track_m", [1.2, 1.5, 1.9])
@pytest.mark.parametrize("wheel_rate", [20000.0, 45000.0, 90000.0])
def test_arb_wheel_rate_and_roll_stiffness_round_trip(track_m, wheel_rate):
    """Two conversions that must invert each other, or one of them has the wrong dimension."""
    roll = ls.arb_wheel_rate_to_roll_stiffness(wheel_rate, track_m)
    back = ls.arb_roll_stiffness_to_wheel_rate(roll, track_m)
    assert back == pytest.approx(wheel_rate, rel=1e-9)


def test_arb_roll_stiffness_scales_with_track_squared():
    """K_phi = k * t^2 / 2: doubling the track quadruples the roll stiffness, not doubles it."""
    single = ls.arb_wheel_rate_to_roll_stiffness(40000.0, 1.0)
    double = ls.arb_wheel_rate_to_roll_stiffness(40000.0, 2.0)
    assert double / single == pytest.approx(4.0, rel=1e-9)
