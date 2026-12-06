"""ApexSim 2.0 published presets: two vehicles, with their provenance on show.

The two vehicle presets are reference baselines for a class, not measured cars.
Every value says where it came from, and the ones that are simply the best
available assumption are tagged ``ASSUMED_DEFAULT`` with the reason, which is
why both presets validate as ``MIXED_ASSUMED`` rather than as anything better.
That is the honest tier for a car nobody has measured.

Formula SAE sets no minimum mass. The rules only use 300 kg as the reference
mass for the impact-attenuator energy calculation (2025 rules F.8.8.2), which
is not a limit on the car; the 300 kg in the FSAE preset is a class-typical
car mass, so it is tagged ``ASSUMED_DEFAULT`` and not ``PUBLISHED_REF``. The
same applies to the class dimensions: the rules set a floor on wheelbase
(1525 mm, V.1.2) and a track ratio (V.1.3.2), not the dimensions of a typical
car, so the wheelbase and track values here are class-typical assumptions with
the rule floor noted as their bound. Tire radii are ``DERIVED`` from the rim
diameter and the section height; suspension rates, damper coefficients, aero
coefficients and brake capacities are ``ASSUMED_DEFAULT`` for the class. Only
the rim diameter is a published class figure. Corner scales, a wheelbase
measurement and an alignment sheet are what replace these rows.
"""

from __future__ import annotations

from typing import Dict, Tuple

from suspensionlab.apexsim.truth_registry import (
    Provenance,
    Quantity,
    SI_UNITS,
    VehicleTruthManifest,
)

_PUBLISHED = Provenance.PUBLISHED_REF
_DERIVED = Provenance.DERIVED
_ASSUMED = Provenance.ASSUMED_DEFAULT

_FSAE_SOURCE = (
    "FSAE class reference baseline: class-typical car mass and dimensions, with the "
    "published rule floors (1525 mm wheelbase, V.1.2; track ratio, V.1.3.2) noted as "
    "bounds. FSAE sets no minimum mass. Not a measured car; corner scales and a "
    "wheelbase measurement would replace these values"
)
_GT3_SOURCE = (
    "GT3 class reference baseline: published class dimensions and typical published "
    "GT3 geometry; not a measured car"
)


def _quantity(name: str, value: float, provenance: Provenance, source_ref: str,
              uncertainty_rel: float | None = None) -> Quantity:
    return Quantity(
        value=float(value),
        unit=SI_UNITS[name],
        provenance=provenance,
        source_ref=source_ref,
        uncertainty_rel=uncertainty_rel,
    )


def _build(
    vehicle_id: str,
    label: str,
    tire_front_id: str,
    tire_rear_id: str,
    rows: Dict[str, Tuple[float, Provenance, str, float | None]],
    references: Dict[str, str],
) -> VehicleTruthManifest:
    quantities = {
        name: _quantity(name, value, provenance, source, uncertainty)
        for name, (value, provenance, source, uncertainty) in rows.items()
    }
    return VehicleTruthManifest(
        vehicle_id=vehicle_id,
        label=label,
        tire_front_id=tire_front_id,
        tire_rear_id=tire_rear_id,
        quantities=quantities,
        references=references,
    )


def fsae_preset() -> VehicleTruthManifest:
    """300 kg FSAE-class single seater on 10 inch slicks."""
    rows = {
        "mass_kg": (300.0, _ASSUMED, "class-typical FSAE car mass including driver; FSAE sets no minimum mass (the 300 kg in rules F.8.8.2 is the impact-attenuator reference mass, not a limit). Corner scales replace it", 0.15),
        "unsprung_mass_kg": (40.0, _ASSUMED, "class-typical unsprung mass, no corner weights available", 0.20),
        "wheelbase_m": (1.55, _ASSUMED, "class-typical FSAE wheelbase; the rules set only a floor of 1525 mm (V.1.2), which bounds this value from below. A wheelbase measurement replaces it", 0.05),
        "cg_height_m": (0.30, _ASSUMED, "no CG measurement; class-typical single seater", 0.15),
        "track_width_front_m": (1.20, _ASSUMED, "class-typical FSAE front track; the rules constrain only the track ratio (smaller track at least 75% of the larger, V.1.3.2). A track measurement replaces it", 0.03),
        "track_width_rear_m": (1.15, _ASSUMED, "class-typical FSAE rear track; the rules constrain only the track ratio (V.1.3.2). A track measurement replaces it", 0.03),
        "weight_dist_front": (0.47, _ASSUMED, "no corner weights; class-typical front weight distribution", 0.05),
        "spring_rate_front_n_per_m": (135000.0, _ASSUMED, "class-typical aero FSAE front spring rate, no measured rate", 0.25),
        "spring_rate_rear_n_per_m": (150000.0, _ASSUMED, "class-typical aero FSAE rear spring rate, no measured rate", 0.25),
        "damper_bump_front_n_s_per_m": (2500.0, _ASSUMED, "class-typical bump damping, no damper dyno", 0.35),
        "damper_rebound_front_n_s_per_m": (3500.0, _ASSUMED, "class-typical rebound damping, no damper dyno", 0.35),
        "damper_bump_rear_n_s_per_m": (2700.0, _ASSUMED, "class-typical bump damping, no damper dyno", 0.35),
        "damper_rebound_rear_n_s_per_m": (3800.0, _ASSUMED, "class-typical rebound damping, no damper dyno", 0.35),
        "tire_radius_front_m": (0.229, _DERIVED, "10 in rim (0.127 m) + 18x7.5-10 section height", 0.02),
        "tire_radius_rear_m": (0.229, _DERIVED, "10 in rim (0.127 m) + 18x7.5-10 section height", 0.02),
        "aero_cla_front_m2": (1.20, _ASSUMED, "class-typical FSAE front downforce coefficient, no aero map", 0.30),
        "aero_cla_rear_m2": (1.60, _ASSUMED, "class-typical FSAE rear downforce coefficient, no aero map", 0.30),
        "aero_cda_m2": (1.10, _ASSUMED, "class-typical FSAE drag area, no coast-down data", 0.25),
        "ride_height_front_m": (0.043, _ASSUMED, "class-typical static front ride height, no setup sheet", 0.15),
        "ride_height_rear_m": (0.045, _ASSUMED, "class-typical static rear ride height, no setup sheet", 0.15),
        "roll_stiffness_front_nm_per_rad": (450.0, _ASSUMED, "derived from class-typical spring and ARB rates, no measured roll stiffness", 0.30),
        "roll_stiffness_rear_nm_per_rad": (380.0, _ASSUMED, "derived from class-typical spring and ARB rates, no measured roll stiffness", 0.30),
        "bumpstop_travel_front_m": (0.030, _ASSUMED, "class-typical bumpstop travel, no bump-stop data", 0.25),
        "bumpstop_travel_rear_m": (0.030, _ASSUMED, "class-typical bumpstop travel, no bump-stop data", 0.25),
        "bumpstop_rate_front_n_per_m": (300000.0, _ASSUMED, "class-typical bumpstop rate, no measured rate", 0.40),
        "bumpstop_rate_rear_n_per_m": (300000.0, _ASSUMED, "class-typical bumpstop rate, no measured rate", 0.40),
        "tire_mu_scale_front": (1.0, _ASSUMED, "neutral friction scale: no on-car tire calibration applied", 0.0),
        "tire_mu_scale_rear": (1.0, _ASSUMED, "neutral friction scale: no on-car tire calibration applied", 0.0),
        "camber_front_rad": (-0.035, _ASSUMED, "class-typical static front camber (-2.0 deg), no alignment sheet", 0.30),
        "camber_rear_rad": (-0.017, _ASSUMED, "class-typical static rear camber (-1.0 deg), no alignment sheet", 0.30),
        "engine_power_w": (60000.0, _ASSUMED, "class-typical 80 hp at the crank, no dyno sheet", 0.20),
        "drive_force_max_n": (1500.0, _ASSUMED, "traction-limited drive force estimate for the class", 0.30),
        "brake_force_max_n": (4000.0, _ASSUMED, "class-typical total brake force at the contact patches", 0.25),
        "brake_balance_front": (0.62, _ASSUMED, "class-typical front brake balance, no brake data", 0.10),
    }
    return _build(
        "preset-fsae-300kg",
        "FSAE 300 kg reference car",
        "ref-fsae-10in-slick",
        "ref-fsae-10in-slick",
        rows,
        {"vehicle_class": "FSAE", "source": _FSAE_SOURCE},
    )


def gt3_preset() -> VehicleTruthManifest:
    """1300 kg GT3-class car on 18 inch slicks."""
    rows = {
        "mass_kg": (1300.0, _PUBLISHED, "GT3 class typical published race mass including driver", 0.03),
        "unsprung_mass_kg": (160.0, _ASSUMED, "class-typical unsprung mass, no corner weights available", 0.20),
        "wheelbase_m": (2.45, _PUBLISHED, "typical published GT3 wheelbase", 0.04),
        "cg_height_m": (0.42, _ASSUMED, "no CG measurement; class-typical GT3", 0.12),
        "track_width_front_m": (1.66, _PUBLISHED, "typical published GT3 front track", 0.03),
        "track_width_rear_m": (1.62, _PUBLISHED, "typical published GT3 rear track", 0.03),
        "weight_dist_front": (0.52, _ASSUMED, "no corner weights; class-typical GT3 front weight distribution", 0.05),
        "spring_rate_front_n_per_m": (300000.0, _ASSUMED, "class-typical GT3 front spring rate, no measured rate", 0.25),
        "spring_rate_rear_n_per_m": (330000.0, _ASSUMED, "class-typical GT3 rear spring rate, no measured rate", 0.25),
        "damper_bump_front_n_s_per_m": (9000.0, _ASSUMED, "class-typical bump damping, no damper dyno", 0.35),
        "damper_rebound_front_n_s_per_m": (12000.0, _ASSUMED, "class-typical rebound damping, no damper dyno", 0.35),
        "damper_bump_rear_n_s_per_m": (9500.0, _ASSUMED, "class-typical bump damping, no damper dyno", 0.35),
        "damper_rebound_rear_n_s_per_m": (13000.0, _ASSUMED, "class-typical rebound damping, no damper dyno", 0.35),
        "tire_radius_front_m": (0.335, _DERIVED, "18 in rim (0.229 m) + 30/68-18 section height", 0.02),
        "tire_radius_rear_m": (0.335, _DERIVED, "18 in rim (0.229 m) + 31/71-18 section height", 0.02),
        "aero_cla_front_m2": (0.85, _ASSUMED, "class-typical GT3 front downforce coefficient, no aero map", 0.25),
        "aero_cla_rear_m2": (1.15, _ASSUMED, "class-typical GT3 rear downforce coefficient, no aero map", 0.25),
        "aero_cda_m2": (1.45, _ASSUMED, "class-typical GT3 drag area, no coast-down data", 0.20),
        "ride_height_front_m": (0.070, _ASSUMED, "class-typical static front ride height, no setup sheet", 0.15),
        "ride_height_rear_m": (0.080, _ASSUMED, "class-typical static rear ride height, no setup sheet", 0.15),
        "roll_stiffness_front_nm_per_rad": (1800.0, _ASSUMED, "derived from class-typical spring and ARB rates, no measured roll stiffness", 0.30),
        "roll_stiffness_rear_nm_per_rad": (1500.0, _ASSUMED, "derived from class-typical spring and ARB rates, no measured roll stiffness", 0.30),
        "bumpstop_travel_front_m": (0.054, _ASSUMED, "class-typical bumpstop travel, no bump-stop data", 0.25),
        "bumpstop_travel_rear_m": (0.055, _ASSUMED, "class-typical bumpstop travel, no bump-stop data", 0.25),
        "bumpstop_rate_front_n_per_m": (800000.0, _ASSUMED, "class-typical bumpstop rate, no measured rate", 0.40),
        "bumpstop_rate_rear_n_per_m": (800000.0, _ASSUMED, "class-typical bumpstop rate, no measured rate", 0.40),
        "tire_mu_scale_front": (1.0, _ASSUMED, "neutral friction scale: no on-car tire calibration applied", 0.0),
        "tire_mu_scale_rear": (1.0, _ASSUMED, "neutral friction scale: no on-car tire calibration applied", 0.0),
        "camber_front_rad": (-0.060, _ASSUMED, "class-typical static front camber (-3.4 deg), no alignment sheet", 0.30),
        "camber_rear_rad": (-0.035, _ASSUMED, "class-typical static rear camber (-2.0 deg), no alignment sheet", 0.30),
        "engine_power_w": (410000.0, _ASSUMED, "class-typical 550 hp, no dyno sheet", 0.15),
        "drive_force_max_n": (12000.0, _ASSUMED, "traction-limited drive force estimate for the class", 0.25),
        "brake_force_max_n": (30000.0, _ASSUMED, "class-typical total brake force at the contact patches", 0.25),
        "brake_balance_front": (0.58, _ASSUMED, "class-typical front brake balance, no brake data", 0.10),
    }
    return _build(
        "preset-gt3-1300kg",
        "GT3 1300 kg reference car",
        "ref-gt3-18in-slick",
        "ref-gt3-18in-slick",
        rows,
        {"vehicle_class": "GT3", "source": _GT3_SOURCE},
    )


def vehicle_presets() -> Dict[str, VehicleTruthManifest]:
    return {m.vehicle_id: m for m in (fsae_preset(), gt3_preset())}
