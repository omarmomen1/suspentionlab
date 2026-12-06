"""The preset roll stiffness must be in N*m/rad, the unit the registry registers.

Both presets carried values that read as N*m/deg: 450 and 380 for the FSAE car, 1800 and
1500 for the GT3. Against a 300 kg car on a 1.20 m track that implies a roll gradient of
60.9 deg/g, and against a 1300 kg car on a 1.62 m track 93.0 deg/g. A car that rolls 60
degrees at one g is not a car. The numbers are the deg-unit values; the registry and the
solver read N*m/rad.
"""
import math

import pytest

from suspensionlab.apexsim.presets import vehicle_presets

GRAVITY = 9.80665


def _roll_gradient_deg_per_g(manifest):
    mass = manifest.quantities["mass_kg"].value
    cg = manifest.quantities["cg_height_m"].value
    k_front = manifest.quantities["roll_stiffness_front_nm_per_rad"].value
    k_rear = manifest.quantities["roll_stiffness_rear_nm_per_rad"].value
    total = k_front + k_rear
    return math.degrees(mass * GRAVITY * cg / total)


def _spring_implied_roll_stiffness(manifest, motion_ratio=0.5902):
    total = 0.0
    for corner in ("front", "rear"):
        k_spring = manifest.quantities[f"spring_rate_{corner}_n_per_m"].value
        track = manifest.quantities[f"track_width_{corner}_m"].value
        wheel_rate = k_spring * motion_ratio ** 2
        total += wheel_rate * track ** 2 / 2.0
    return total


@pytest.mark.parametrize("preset_id", ["preset-fsae-300kg", "preset-gt3-1300kg"])
def test_implied_roll_gradient_is_a_car_and_not_a_boat(preset_id):
    gradient = _roll_gradient_deg_per_g(vehicle_presets()[preset_id])
    assert 0.3 <= gradient <= 5.0, f"{preset_id}: implied roll gradient {gradient:.1f} deg/g"


@pytest.mark.parametrize("preset_id", ["preset-fsae-300kg", "preset-gt3-1300kg"])
def test_roll_stiffness_is_the_same_order_as_the_springs_it_is_built_from(preset_id):
    manifest = vehicle_presets()[preset_id]
    stated = (
        manifest.quantities["roll_stiffness_front_nm_per_rad"].value
        + manifest.quantities["roll_stiffness_rear_nm_per_rad"].value
    )
    implied = _spring_implied_roll_stiffness(manifest)
    ratio = stated / implied
    assert 0.3 <= ratio <= 3.0, f"{preset_id}: stated {stated:.0f} vs spring-implied {implied:.0f} N*m/rad ({ratio:.3f}x)"
