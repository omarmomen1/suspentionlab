"""ApexSim 2.0 truth registry.

Every physical parameter used by the ApexSim 2.0 solver enters through this
module. A parameter is a :class:`Quantity`: a number, an SI unit, a provenance
tag, the source it came from, and its uncertainty. Nothing here invents a
value, and nothing here fills a gap silently: a manifest that is missing a
required quantity or carries an assumed default reports that in
``epistemic_warnings`` and is never allowed to claim a certified tier.

Provenance ladder (highest to lowest trust):

``MEASURED``        measured on the actual car / tire / track
``DERIVED``         computed from measured quantities (source_ref names the derivation)
``PUBLISHED_REF``   taken from a published reference (a tire data sheet, a manufacturer spec)
``USER_INPUT``      typed by the engineer for this run
``ASSUMED_DEFAULT`` a value we supplied because nothing better existed

``ASSUMED_DEFAULT`` is never silent: it appears in ``epistemic_warnings`` and it
downgrades the manifest to ``MIXED_ASSUMED``.
"""

from __future__ import annotations

import hashlib
import json
import math
from enum import Enum
from typing import Dict, List, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Provenance(str, Enum):
    """Where a number came from."""

    MEASURED = "MEASURED"
    DERIVED = "DERIVED"
    PUBLISHED_REF = "PUBLISHED_REF"
    USER_INPUT = "USER_INPUT"
    ASSUMED_DEFAULT = "ASSUMED_DEFAULT"
    # An unmeasured reference estimate (never wind-tunnel or CFD truth). Accepted on a supplied
    # aero map so a team can flag its own map as an estimate; treated like ASSUMED_DEFAULT.
    REFERENCE_ESTIMATE = "REFERENCE_ESTIMATE"


AERO_BADGE_ESTIMATE = "UNMEASURED_REFERENCE_ESTIMATE"
AERO_BADGE_SUPPLIED = "SUPPLIED_NOT_VERIFIED"
AERO_BADGE_MEASURED = "MEASURED_MAP"


class ConfidenceTier(str, Enum):
    """What the manifest as a whole has earned. Never inflated."""

    CERTIFIED_MEASURED = "CERTIFIED_MEASURED"
    PUBLISHED_REFERENCE = "PUBLISHED_REFERENCE"
    MIXED_ASSUMED = "MIXED_ASSUMED"


class TruthRegistryError(ValueError):
    """Base class for registry errors. All of them are loud on purpose."""


class UnitError(TruthRegistryError):
    """A quantity was supplied in a unit that is not the registry's SI unit."""


class MissingQuantityError(TruthRegistryError):
    """A required quantity was not supplied. There is no default for it."""


class Quantity(BaseModel):
    """One physical parameter with its unit, provenance and uncertainty."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float
    unit: str
    provenance: Provenance
    source_ref: Optional[str] = None
    uncertainty_abs: Optional[float] = None
    uncertainty_rel: Optional[float] = None

    @field_validator("value")
    @classmethod
    def _finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("quantity value must be finite")
        return float(v)

    @field_validator("unit")
    @classmethod
    def _unit_present(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("quantity unit must be a non-empty SI unit string")
        return v.strip()

    @field_validator("uncertainty_abs", "uncertainty_rel")
    @classmethod
    def _non_negative(cls, v: Optional[float]) -> Optional[float]:
        if v is None:
            return None
        if not math.isfinite(v) or v < 0:
            raise ValueError("uncertainty must be finite and non-negative")
        return float(v)

    def relative_uncertainty(self) -> Optional[float]:
        """Best available relative uncertainty, or None when nothing is known."""
        if self.uncertainty_rel is not None:
            return self.uncertainty_rel
        if self.uncertainty_abs is not None:
            if self.value == 0.0:
                return None
            return abs(self.uncertainty_abs / self.value)
        return None

    def to_dict(self) -> dict:
        return {
            "value": self.value,
            "unit": self.unit,
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "uncertainty_abs": self.uncertainty_abs,
            "uncertainty_rel": self.uncertainty_rel,
        }


def _q(value: float, unit: str, provenance: Provenance, source_ref: Optional[str],
       uncertainty_abs: Optional[float] = None,
       uncertainty_rel: Optional[float] = None) -> Quantity:
    return Quantity(
        value=value,
        unit=unit,
        provenance=provenance,
        source_ref=source_ref,
        uncertainty_abs=uncertainty_abs,
        uncertainty_rel=uncertainty_rel,
    )


def measured(value: float, unit: str, source_ref: str, **kw) -> Quantity:
    return _q(value, unit, Provenance.MEASURED, source_ref, **kw)


def derived(value: float, unit: str, source_ref: str, **kw) -> Quantity:
    return _q(value, unit, Provenance.DERIVED, source_ref, **kw)


def published(value: float, unit: str, source_ref: str, **kw) -> Quantity:
    return _q(value, unit, Provenance.PUBLISHED_REF, source_ref, **kw)


def user_input(value: float, unit: str, source_ref: str, **kw) -> Quantity:
    return _q(value, unit, Provenance.USER_INPUT, source_ref, **kw)


def assumed_default(value: float, unit: str, source_ref: str, **kw) -> Quantity:
    """An assumed value. Always carries the reason it had to be assumed."""
    if not source_ref:
        raise TruthRegistryError("an ASSUMED_DEFAULT quantity must name why it was assumed")
    return _q(value, unit, Provenance.ASSUMED_DEFAULT, source_ref, **kw)


#: Required quantities and the exact SI unit each one must arrive in.
#: A missing entry is reported, never defaulted.
SI_UNITS: Dict[str, str] = {
    "mass_kg": "kg",
    "unsprung_mass_kg": "kg",
    "wheelbase_m": "m",
    "cg_height_m": "m",
    "track_width_front_m": "m",
    "track_width_rear_m": "m",
    "weight_dist_front": "1",
    "spring_rate_front_n_per_m": "N/m",
    "spring_rate_rear_n_per_m": "N/m",
    "damper_bump_front_n_s_per_m": "N*s/m",
    "damper_rebound_front_n_s_per_m": "N*s/m",
    "damper_bump_rear_n_s_per_m": "N*s/m",
    "damper_rebound_rear_n_s_per_m": "N*s/m",
    "tire_radius_front_m": "m",
    "tire_radius_rear_m": "m",
    "aero_cla_front_m2": "m^2",
    "aero_cla_rear_m2": "m^2",
    "aero_cda_m2": "m^2",
    "ride_height_front_m": "m",
    "ride_height_rear_m": "m",
    "roll_stiffness_front_nm_per_rad": "N*m/rad",
    "roll_stiffness_rear_nm_per_rad": "N*m/rad",
    "bumpstop_travel_front_m": "m",
    "bumpstop_travel_rear_m": "m",
    "bumpstop_rate_front_n_per_m": "N/m",
    "bumpstop_rate_rear_n_per_m": "N/m",
    "tire_mu_scale_front": "1",
    "tire_mu_scale_rear": "1",
    "camber_front_rad": "rad",
    "camber_rear_rad": "rad",
    "engine_power_w": "W",
    "drive_force_max_n": "N",
    "brake_force_max_n": "N",
    "brake_balance_front": "1",
    "installation_ratio_front": "-",
    "installation_ratio_rear": "-",
}

#: Quantities a manifest may state but never has to. Each one is unit-checked and
#: provenance-audited like every other quantity when it is present, and is not
#: reported as missing when it is absent: a car that does not state one keeps
#: exactly the behaviour it had before the quantity existed.
OPTIONAL_QUANTITIES: Tuple[str, ...] = (
    "installation_ratio_front",
    "installation_ratio_rear",
)

#: Quantities the lap engine reads for every run. Kept explicit so a manifest
#: cannot quietly omit one and still produce a lap time.
LAP_ENGINE_REQUIRED: Tuple[str, ...] = (
    "mass_kg",
    "unsprung_mass_kg",
    "wheelbase_m",
    "cg_height_m",
    "track_width_front_m",
    "track_width_rear_m",
    "weight_dist_front",
    "spring_rate_front_n_per_m",
    "spring_rate_rear_n_per_m",
    "damper_bump_front_n_s_per_m",
    "damper_rebound_front_n_s_per_m",
    "damper_bump_rear_n_s_per_m",
    "damper_rebound_rear_n_s_per_m",
    "tire_radius_front_m",
    "tire_radius_rear_m",
    "aero_cla_front_m2",
    "aero_cla_rear_m2",
    "aero_cda_m2",
    "ride_height_front_m",
    "ride_height_rear_m",
    "roll_stiffness_front_nm_per_rad",
    "roll_stiffness_rear_nm_per_rad",
    "bumpstop_travel_front_m",
    "bumpstop_travel_rear_m",
    "bumpstop_rate_front_n_per_m",
    "bumpstop_rate_rear_n_per_m",
    "tire_mu_scale_front",
    "tire_mu_scale_rear",
    "camber_front_rad",
    "camber_rear_rad",
    "engine_power_w",
    "drive_force_max_n",
    "brake_force_max_n",
    "brake_balance_front",
)


class ManifestValidation(BaseModel):
    """The audit result for one manifest. This is what the UI shows."""

    model_config = ConfigDict(extra="forbid")

    run_hash: str
    confidence_tier: ConfidenceTier
    epistemic_warnings: List[str]
    missing_quantities: List[str]
    assumed_defaults: List[str]
    unsourced_quantities: List[str]
    checked_quantities: int
    provenance_counts: Dict[str, int]
    aero_basis: Dict[str, object] = Field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "run_hash": self.run_hash,
            "confidence_tier": self.confidence_tier.value,
            "epistemic_warnings": list(self.epistemic_warnings),
            "missing_quantities": list(self.missing_quantities),
            "assumed_defaults": list(self.assumed_defaults),
            "unsourced_quantities": list(self.unsourced_quantities),
            "checked_quantities": self.checked_quantities,
            "provenance_counts": dict(self.provenance_counts),
            "aero_basis": dict(self.aero_basis),
        }


class AeroMapSpec(BaseModel):
    """Optional front/rear ride-height aero map, supplied by the caller with its source.

    Axes are ride heights in metres. Grids are indexed [front ride][rear ride] and hold
    CLA front and CLA rear in m^2. Drag area stays the manifest's single CdA (not mapped). ApexSim never ships a map: this
    exists so a team can supply CFD or wind-tunnel data and have the run say so.
    """

    model_config = ConfigDict(extra="forbid")

    provenance: Provenance
    source_ref: str = Field(min_length=3, max_length=300)
    ride_front_m: List[float] = Field(min_length=2, max_length=25)
    ride_rear_m: List[float] = Field(min_length=2, max_length=25)
    cla_front_m2: List[List[float]]
    cla_rear_m2: List[List[float]]

    @field_validator("ride_front_m", "ride_rear_m")
    @classmethod
    def _axis(cls, v: List[float]) -> List[float]:
        if any((not math.isfinite(x)) or x <= 0.0 for x in v):
            raise ValueError("ride-height axes must be finite and positive (metres)")
        if any(b <= a for a, b in zip(v, v[1:])):
            raise ValueError("ride-height axes must be strictly increasing")
        return v

    @model_validator(mode="after")
    def _grids(self) -> "AeroMapSpec":
        shape = (len(self.ride_front_m), len(self.ride_rear_m))
        for name in ("cla_front_m2", "cla_rear_m2"):
            grid = getattr(self, name)
            if grid is None:
                continue
            if len(grid) != shape[0] or any(len(r) != shape[1] for r in grid):
                raise ValueError(f"{name} must be {shape[0]} rows (front ride) x {shape[1]} columns (rear ride)")
            for row in grid:
                for x in row:
                    if not math.isfinite(x) or x < 0.0:
                        raise ValueError(f"{name} must be finite and non-negative")
        return self

    def canonical(self) -> dict:
        return {
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "ride_front_m": [repr(float(x)) for x in self.ride_front_m],
            "ride_rear_m": [repr(float(x)) for x in self.ride_rear_m],
            "cla_front_m2": [[repr(float(x)) for x in r] for r in self.cla_front_m2],
            "cla_rear_m2": [[repr(float(x)) for x in r] for r in self.cla_rear_m2],
        }


class DriveLayout(str, Enum):
    """Which axle or axles the engine drives."""

    FWD = "FWD"
    RWD = "RWD"
    AWD = "AWD"


class DriveSpec(BaseModel):
    """Which axle drives, and how the drive force is split, with its provenance.

    A drive layout is not a number, so it cannot be a :class:`Quantity`. It carries the same
    provenance tags a quantity carries, and its torque split is a quantity in SI (a ratio in
    ``1``, the front share of the drive force), so both are audited the way every other input
    is: a layout a manufacturer publishes is ``PUBLISHED_REF``, and a layout nobody published
    is an ``ASSUMED_DEFAULT`` that names why it had to be assumed.

    A car that states no drive spec keeps the behaviour the engine had before this field
    existed: traction is limited by the rear axle. That is reported as ``NOT_STATED`` by
    :meth:`VehicleTruthManifest.drive_basis`, never silently.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    layout: DriveLayout
    provenance: Provenance
    source_ref: Optional[str] = None
    #: Front share of the drive force, a ratio in ``1``. Stated for an AWD car whose centre
    #: differential or clutch pack has a known split; omitted when nobody published one.
    torque_split_front: Optional[Quantity] = None

    @field_validator("source_ref")
    @classmethod
    def _source_present(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("source_ref must be absent or non-empty")
        return None if v is None else v.strip()

    @model_validator(mode="after")
    def _split_agrees_with_layout(self) -> "DriveSpec":
        split = self.torque_split_front
        if split is None:
            return self
        if split.unit != "1":
            raise UnitError("drive torque split is a ratio in '1' (the front share of the drive force)")
        if not 0.0 <= split.value <= 1.0:
            raise TruthRegistryError(
                "drive torque split must be a front share in [0, 1], got %g" % split.value
            )
        if self.layout is DriveLayout.FWD and abs(split.value - 1.0) > 1e-9:
            raise TruthRegistryError(
                "a front-wheel-drive car puts all of its drive force on the front axle, so its "
                "torque split is 1.0, not %g" % split.value
            )
        if self.layout is DriveLayout.RWD and abs(split.value) > 1e-9:
            raise TruthRegistryError(
                "a rear-wheel-drive car puts all of its drive force on the rear axle, so its "
                "torque split is 0.0, not %g" % split.value
            )
        if self.layout is DriveLayout.AWD and not 0.0 < split.value < 1.0:
            raise TruthRegistryError(
                "an all-wheel-drive car splits its drive force between the axles, so its front "
                "share must be inside (0, 1), not %g" % split.value
            )
        return self

    def canonical(self) -> dict:
        return {
            "layout": self.layout.value,
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "torque_split_front": (
                None if self.torque_split_front is None else repr(float(self.torque_split_front.value))
            ),
        }

    def to_dict(self) -> dict:
        return {
            "layout": self.layout.value,
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "torque_split_front": (
                None if self.torque_split_front is None else self.torque_split_front.to_dict()
            ),
        }


class VehicleTruthManifest(BaseModel):
    """A vehicle described entirely as quantities with provenance."""

    model_config = ConfigDict(extra="forbid")

    vehicle_id: str
    label: str
    tire_front_id: str
    tire_rear_id: str
    quantities: Dict[str, Quantity] = Field(default_factory=dict)
    references: Dict[str, str] = Field(default_factory=dict)
    aero_map: Optional[AeroMapSpec] = None
    #: Which axle drives. Optional: a manifest without one keeps the engine's historical
    #: rear-drive traction limit and reports that it did so.
    drive: Optional[DriveSpec] = None

    # ── reads ────────────────────────────────────────────────────────────
    def require(self, name: str) -> Quantity:
        """Return a quantity or raise. Never substitutes a default."""
        try:
            return self.quantities[name]
        except KeyError:
            raise MissingQuantityError(
                f"{name} is not in the manifest for {self.vehicle_id}; ApexSim 2.0 has no default for it"
            ) from None

    def value(self, name: str) -> float:
        return self.require(name).value

    def require_all(self, names: Tuple[str, ...] = LAP_ENGINE_REQUIRED) -> None:
        missing = [n for n in names if n not in self.quantities]
        if missing:
            raise MissingQuantityError(
                "manifest for %s is missing required quantities: %s"
                % (self.vehicle_id, ", ".join(missing))
            )

    def with_overrides(self, overrides: Mapping[str, Quantity]) -> "VehicleTruthManifest":
        """A copy with some quantities replaced. The original is untouched."""
        merged = dict(self.quantities)
        for name, quantity in overrides.items():
            if name not in SI_UNITS:
                raise TruthRegistryError(f"override '{name}' is not a registered quantity")
            if quantity.unit != SI_UNITS[name]:
                raise UnitError(f"{name} must be {SI_UNITS[name]}, got {quantity.unit}")
            merged[name] = quantity
        return self.model_copy(update={"quantities": merged})

    # ── audit ────────────────────────────────────────────────────────────
    def validate_manifest(self) -> ManifestValidation:
        """Check units, provenance and completeness. Loud on a bad unit."""
        missing: List[str] = []
        assumed: List[str] = []
        unsourced: List[str] = []
        warnings: List[str] = []
        counts: Dict[str, int] = {p.value: 0 for p in Provenance}

        for name in SI_UNITS:
            quantity = self.quantities.get(name)
            if quantity is None:
                if name in OPTIONAL_QUANTITIES:
                    continue
                missing.append(name)
                warnings.append(f"MISSING:{name} - no value supplied, ApexSim 2.0 will not guess one")
                continue
            expected_unit = SI_UNITS[name]
            if quantity.unit != expected_unit:
                raise UnitError(
                    f"{name} must be supplied in {expected_unit} (SI), got '{quantity.unit}'"
                )
            if name in OPTIONAL_QUANTITIES and not 0.0 < quantity.value <= 1.5:
                raise TruthRegistryError(
                    "%s must be a ratio in (0, 1.5] (spring travel divided by wheel travel), got %g"
                    % (name, quantity.value)
                )
            counts[quantity.provenance.value] += 1
            if quantity.provenance in (Provenance.ASSUMED_DEFAULT, Provenance.REFERENCE_ESTIMATE):
                assumed.append(name)
                reason = quantity.source_ref or "no reason recorded"
                warnings.append(
                    f"{quantity.provenance.value}:{name} = {quantity.value:g} {quantity.unit} ({reason})"
                )
            elif quantity.provenance in (
                Provenance.MEASURED,
                Provenance.DERIVED,
                Provenance.PUBLISHED_REF,
            ) and not quantity.source_ref:
                unsourced.append(name)
                warnings.append(
                    f"UNSOURCED:{name} claims {quantity.provenance.value} but names no source"
                )

        if self.aero_map is not None:
            amap = self.aero_map
            counts[amap.provenance.value] += 1
            warnings.append(
                f"AERO_MAP:{amap.provenance.value} source={amap.source_ref} "
                "(ride-height map supplied by the caller; ApexSim does not ship one)"
            )
            if amap.provenance is Provenance.ASSUMED_DEFAULT:
                assumed.append("aero_map")
                warnings.append("ASSUMED_DEFAULT:aero_map")
            elif amap.provenance is Provenance.REFERENCE_ESTIMATE:
                assumed.append("aero_map")
                warnings.append("REFERENCE_ESTIMATE:aero_map")

        if self.drive is not None:
            drive = self.drive
            counts[drive.provenance.value] += 1
            warnings.append(
                "DRIVE_LAYOUT:%s (%s%s)"
                % (
                    drive.layout.value,
                    drive.provenance.value,
                    "" if not drive.source_ref else ": " + drive.source_ref,
                )
            )
            if drive.provenance in (Provenance.ASSUMED_DEFAULT, Provenance.REFERENCE_ESTIMATE):
                assumed.append("drive_layout")
            elif drive.provenance in (
                Provenance.MEASURED,
                Provenance.DERIVED,
                Provenance.PUBLISHED_REF,
            ) and not drive.source_ref:
                unsourced.append("drive_layout")
                warnings.append("UNSOURCED:drive_layout claims %s but names no source" % drive.provenance.value)
            if drive.layout is DriveLayout.AWD and drive.torque_split_front is None:
                # Refusing the run would be worse than labelling it: a Haldex or an active
                # centre diff has no single published split, so an owner asked for one types
                # 0.5 to get past the validator and an honest labelled bound becomes an
                # invented constant. The run is allowed and says what its limit is.
                warnings.append(
                    "AWD_SPLIT_NOT_STATED_UPPER_BOUND - all-wheel drive with no stated torque "
                    "split: the drive force is apportioned freely between the axles, so the "
                    "traction limit is an ideal upper bound on acceleration, not a fixed "
                    "mechanical differential. State torque_split_front to bound it."
                )
        else:
            warnings.append(
                "DRIVE_LAYOUT_NOT_STATED - traction is modelled as rear-wheel drive, the "
                "engine's behaviour for every car before drive layout was an input; state the "
                "layout to change it"
            )

        aero_basis = self._aero_basis()
        if aero_basis["badge"] == AERO_BADGE_ESTIMATE:
            warnings.append(
                "REFERENCE_ESTIMATE:aero " + str(aero_basis["note"])
            )

        tier = self._tier(missing, assumed, unsourced, counts)
        return ManifestValidation(
            run_hash=self.run_hash(),
            confidence_tier=tier,
            epistemic_warnings=warnings,
            missing_quantities=missing,
            assumed_defaults=assumed,
            unsourced_quantities=unsourced,
            checked_quantities=len(SI_UNITS)
            - len(missing)
            - sum(1 for name in OPTIONAL_QUANTITIES if name not in self.quantities),
            provenance_counts=counts,
            aero_basis=aero_basis,
        )

    def drive_basis(self) -> Dict[str, object]:
        """What this car's drive layout changes, and what it must not change.

        Reported with every run so a page can say both halves: which axle's grip limits the
        acceleration, and that steady-state lateral grip does not depend on the answer.
        """
        layout = "NOT_STATED" if self.drive is None else self.drive.layout.value
        split = None if self.drive is None or self.drive.torque_split_front is None else float(
            self.drive.torque_split_front.value
        )
        if layout == "FWD":
            allocation = "the front axle carries the whole drive force, so front-axle grip limits acceleration"
        elif layout == "RWD":
            allocation = "the rear axle carries the whole drive force, so rear-axle grip limits acceleration"
        elif layout == "AWD" and split is not None:
            allocation = (
                "the drive force is split %g%% front / %g%% rear, and each axle's remaining grip "
                "limits its own share" % (100.0 * split, 100.0 * (1.0 - split))
            )
        elif layout == "AWD":
            allocation = (
                "the drive force may be apportioned freely between the axles, so both axles' "
                "remaining grip is available. No torque split was stated, so this is the best "
                "case for any real centre differential and an upper bound on acceleration"
            )
        else:
            allocation = (
                "the rear axle carries the whole drive force. This manifest states no drive "
                "layout, so the engine uses the rear-drive limit it has always used"
            )
        return {
            "layout": layout,
            "provenance": None if self.drive is None else self.drive.provenance.value,
            "source_ref": None if self.drive is None else self.drive.source_ref,
            "torque_split_front": split,
            "traction_allocation": allocation,
            "changes": (
                "which axle's remaining grip limits the drive force a corner can take, and "
                "therefore traction-limited exit speed and lap time. It also sets the axle that "
                "saturates first when the car is accelerating out of a corner."
            ),
            "does_not_change": (
                "steady-state lateral grip and balance. The cornering limit is evaluated with no "
                "drive force on the tyres, so on a constant-radius skidpad an all-wheel-drive car "
                "and the same car with its drive force set to zero reach the same peak lateral g. "
                "That is the correct answer rather than an ignored input: lateral grip in a steady "
                "corner does not depend on which axle is driven. The limit is solved at Fx = 0: no "
                "drive force at all, so the small tractive force a driven axle supplies against "
                "drag and rolling resistance at constant speed is not taken off its lateral "
                "capacity. On the friction ellipse that costs a sliver of grip; it is negligible "
                "at skidpad speed and grows with speed, and leaving it out means the reported "
                "cornering limit is very slightly optimistic rather than pessimistic."
            ),
            "not_modelled": (
                "power-on balance. Drive force does consume the lateral capacity of the axle "
                "carrying it, and this engine does not evaluate the cornering limit with drive on "
                "the tyres; combined load enters one way only, through the traction limit "
                "shrinking as lateral demand grows. So it does not predict power-on understeer or "
                "oversteer, and it does not model a centre differential's lock-up, torque "
                "vectoring, a clutch or a launch."
            ),
        }

    def _aero_basis(self) -> Dict[str, object]:
        """What the aerodynamics in this run rest on, for the UI badge and the report.

        Pure labelling: it reads provenance tags and never changes a value or the run hash.
        """
        estimate_tags = (Provenance.ASSUMED_DEFAULT, Provenance.REFERENCE_ESTIMATE)
        if self.aero_map is not None:
            amap = self.aero_map
            measured_map = amap.provenance is Provenance.MEASURED
            estimate = amap.provenance in estimate_tags
            return {
                "basis": "SUPPLIED_MAP",
                "provenance": amap.provenance.value,
                "source_ref": amap.source_ref,
                "ride_height_dependence": True,
                "badge": AERO_BADGE_ESTIMATE if estimate else (AERO_BADGE_MEASURED if measured_map else AERO_BADGE_SUPPLIED),
                "note": (
                    "Ride-height aero map: front and rear lift coefficient interpolated on a two-axis "
                    "ride-height grid, tagged an unmeasured estimate, not measured wind-tunnel or CFD data. "
                    "Drag area is not mapped, and ride heights outside the grid refuse the run rather than "
                    "extrapolate. Full disclosure: /docs/aero-model"
                    if estimate
                    else "ride-height aero map supplied by the caller; ApexSim does not verify its source"
                ),
            }
        names = ("aero_cla_front_m2", "aero_cla_rear_m2", "aero_cda_m2")
        tags = [self.quantities[n].provenance for n in names if n in self.quantities]
        estimate = any(t in estimate_tags for t in tags)
        return {
            "basis": "SCALAR_COEFFICIENTS",
            "provenance": sorted({t.value for t in tags}),
            "source_ref": None,
            "ride_height_dependence": False,
            "badge": AERO_BADGE_ESTIMATE if estimate else AERO_BADGE_SUPPLIED,
            "note": (
                "single static ClA and CdA with no ride-height dependence; an unmeasured reference "
                "estimate, not wind-tunnel truth. Supply a measured ride-height aero map to replace it"
                if estimate
                else "single static ClA and CdA supplied by the caller, no ride-height dependence"
            ),
        }

    def _tier(
        self,
        missing: List[str],
        assumed: List[str],
        unsourced: List[str],
        counts: Dict[str, int],
    ) -> ConfidenceTier:
        if missing or assumed or unsourced:
            return ConfidenceTier.MIXED_ASSUMED
        if counts.get(Provenance.PUBLISHED_REF.value, 0) > 0:
            return ConfidenceTier.PUBLISHED_REFERENCE
        if counts.get(Provenance.MEASURED.value, 0) > 0:
            return ConfidenceTier.CERTIFIED_MEASURED
        # Nothing measured and nothing published. A manifest of user-supplied and derived
        # quantities used to fall through to PUBLISHED_REFERENCE, which claimed a publication
        # that does not exist: the owner's own numbers are not a published reference. The
        # closest tier that claims less is MIXED_ASSUMED - it says unverified, which is true.
        return ConfidenceTier.MIXED_ASSUMED

    # ── fingerprint ──────────────────────────────────────────────────────
    def run_hash(self) -> str:
        """Deterministic SHA-256 over every value, unit and provenance tag."""
        payload = {
            "vehicle_id": self.vehicle_id,
            "label": self.label,
            "tire_front_id": self.tire_front_id,
            "tire_rear_id": self.tire_rear_id,
            "references": {k: self.references[k] for k in sorted(self.references)},
            "quantities": {
                name: {
                    "value": repr(float(self.quantities[name].value)),
                    "unit": self.quantities[name].unit,
                    "provenance": self.quantities[name].provenance.value,
                    "source_ref": self.quantities[name].source_ref,
                    "uncertainty_abs": self.quantities[name].uncertainty_abs,
                    "uncertainty_rel": self.quantities[name].uncertainty_rel,
                }
                for name in sorted(self.quantities)
            },
        }
        if self.aero_map is not None:
            # only present when a map is supplied, so every map-less hash is unchanged
            payload["aero_map"] = self.aero_map.canonical()
        if self.drive is not None:
            # only present when a drive spec is stated, so a manifest that states none hashes
            # exactly as it did before drive layout was an input
            payload["drive"] = self.drive.canonical()
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        return {
            "vehicle_id": self.vehicle_id,
            "label": self.label,
            "tire_front_id": self.tire_front_id,
            "tire_rear_id": self.tire_rear_id,
            "references": dict(self.references),
            "quantities": {k: v.to_dict() for k, v in self.quantities.items()},
            **({"aero_map": self.aero_map.canonical()} if self.aero_map is not None else {}),
            **({"drive": self.drive.to_dict()} if self.drive is not None else {}),
        }
