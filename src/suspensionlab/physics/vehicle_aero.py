"""
physics/vehicle_aero.py
=======================
One aero figure per vehicle preset, with one provenance label.

The four physics modules used to carry their own drag defaults, so the same
preset got a road car's drag on /handling and a GT3's on /lap-sim, 2.5x apart,
and no page could say which figure it had used. This module is the single owner
of that number.

Provenance vocabulary is apexsim.truth_registry.Provenance, the same one the
pages badge numbers with, so a reader can tell a measured figure from a
well-chosen one:

  MEASURED          a measurement of this vehicle exists and was used
  PUBLISHED_REF     a published figure for this vehicle class exists and was used
  ASSUMED_DEFAULT   class-typical: chosen because it is plausible for the class,
                    with published corroboration where we have it. It does not
                    measure this car.

A published distribution can corroborate an ASSUMED_DEFAULT figure. It cannot
upgrade it: a median across 393 other vehicles is not a measurement of this one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from suspensionlab.apexsim.truth_registry import Provenance


@dataclass(frozen=True)
class AeroFigure:
    """Drag and downforce for one vehicle, as areas rather than bare coefficients.

    Cd and CL only mean something beside an area, so both are stored multiplied
    out: cda_m2 is the drag area, cla_m2 the downforce area. A module that needs
    coefficients divides by `reference_area_m2`, which is the area this figure
    was stated against.
    """

    cda_m2: float
    """Drag area, Cd * A [m^2]. The number a drag force actually needs."""

    cla_m2: float
    """Downforce area, CL * A [m^2]. Zero means the vehicle is treated as having
    no downforce, which is a statement, not a missing value."""

    reference_area_m2: float
    """Frontal area the coefficients are quoted against [m^2]."""

    provenance: Provenance
    """Where the figure came from."""

    reason: str
    """Why this value, in words a reader can check."""

    corroboration: Optional[str] = None
    """A published distribution or figure that supports the value without
    measuring it. Never a substitute for provenance."""

    source: Optional[str] = None
    """Where a reader can go to check the corroboration."""

    @property
    def cd(self) -> float:
        return self.cda_m2 / self.reference_area_m2

    @property
    def cl(self) -> float:
        return self.cla_m2 / self.reference_area_m2

    def drag_force(self, speed_mps: float, rho: float = 1.225) -> float:
        return 0.5 * rho * self.cda_m2 * speed_mps * speed_mps

    def downforce(self, speed_mps: float, rho: float = 1.225) -> float:
        return 0.5 * rho * self.cla_m2 * speed_mps * speed_mps

    def as_dict(self) -> dict:
        """The shape a page or an API response shows, label included."""
        return {
            "cda_m2": round(self.cda_m2, 3),
            "cla_m2": round(self.cla_m2, 3),
            "reference_area_m2": self.reference_area_m2,
            "cd": round(self.cd, 3),
            "cl": round(self.cl, 3),
            "provenance": self.provenance.value,
            "reason": self.reason,
            "corroboration": self.corroboration,
            "source": self.source,
        }


# The published distribution the compact figure is chosen inside. It corroborates
# a class-typical value; it does not measure the car in front of you.
_EPA_COMPACT_CDA = (
    "EPA certified CdA across 393 compact-name vehicles in the 2016 Test Car List: "
    "median 0.622 m2, p10-p90 0.498-0.840 m2."
)


AERO_BY_PRESET: dict[str, AeroFigure] = {
    "compact_hatchback": AeroFigure(
        cda_m2=0.63,
        cla_m2=0.22,
        reference_area_m2=2.20,
        provenance=Provenance.ASSUMED_DEFAULT,
        reason=(
            "Class-typical compact passenger car. Drag area is set at the median of the "
            "published compact distribution, not measured on this car; downforce area is "
            "the small positive lift-area a road car carries at speed."
        ),
        corroboration=_EPA_COMPACT_CDA,
        source="https://www.epa.gov/compliance/test-car-list-data-year-2016",
    ),
    "gt3_touring": AeroFigure(
        cda_m2=1.41,
        cla_m2=3.33,
        reference_area_m2=2.02,
        provenance=Provenance.ASSUMED_DEFAULT,
        reason=(
            "Class-typical GT3 magnitudes: Cd 0.70 and CL 1.65 over 2.02 m2, the figures "
            "physics/lap_sim.py already carried for this class. No published series "
            "baseline exists for a GT3 drag or downforce figure."
        ),
    ),
    "formula_sae": AeroFigure(
        cda_m2=1.44,
        cla_m2=3.52,
        reference_area_m2=1.60,
        provenance=Provenance.ASSUMED_DEFAULT,
        reason=(
            "Class-typical open-wheeler magnitudes: Cd 0.90 and CL 2.20 over 1.60 m2, the "
            "figures physics/lap_sim.py AeroMap already carried. A Formula SAE car's aero "
            "package varies too much between teams for a single published figure to exist."
        ),
    ),
}

DEFAULT_PRESET = "compact_hatchback"


def aero_for_preset(preset: Optional[str]) -> AeroFigure:
    """The one aero figure for a preset. Unknown or missing falls back to the road car.

    Falling back is deliberate and visible: the figure's provenance is
    ASSUMED_DEFAULT, so a caller that shows it says so.
    """
    if preset and preset in AERO_BY_PRESET:
        return AERO_BY_PRESET[preset]
    return AERO_BY_PRESET[DEFAULT_PRESET]
