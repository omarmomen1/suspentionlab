"""Corner masses come from the vehicle, or from a labelled class-typical assumption.

Nine services used to fill a missing corner mass with a literal: 45.0 kg unsprung in seven
of them, 40.0 in two and 35.0 in one, and a sprung mass of 320.0, 350.0 or 300.0 kg. Those
numbers are not measurements and they were not labelled, and one of them decides a
pass/fail verdict the app shows (the tire-lift constraint in `experiment_service`). A car
told it passes a contact-patch constraint it does not pass is a setup somebody ships.

A caller either supplies the mass or gets a class-typical value that says on the page, in
the run output and in the constraint detail that it is an assumption. Refusing outright is
the last resort, not the first: a page that will not answer is a dead page, and the honest
fix is a number labelled as an assumption, not a blank.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Tuple

_FIELD_NAMES = {
    "m_s": "sprung mass per corner (m_s)",
    "m_u": "unsprung mass per corner (m_u)",
}


#: Class-typical per-corner masses, used only when the caller supplies none. Both are
#: assumptions, not measurements: the right value depends on the car. 35 kg unsprung is a
#: typical single-seater corner; 300 kg sprung is a typical 1200 kg car's corner.
CLASS_TYPICAL_CORNER_MASS = {"m_s": 300.0, "m_u": 35.0}


@dataclass(frozen=True)
class CornerMassResolution:
    """The masses a calculation ran with, and which of them were assumed."""

    m_s: float
    m_u: float
    assumed: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_assumed(self) -> bool:
        return bool(self.assumed)

    def notice(self) -> str | None:
        """One line for a report, a page or a constraint detail. None when nothing was assumed."""
        if not self.assumed:
            return None
        parts = [f"{name} {CLASS_TYPICAL_CORNER_MASS[name]:.0f} kg" for name in self.assumed]
        return (
            "corner mass assumed class-typical ("
            + ", ".join(parts)
            + "): the vehicle record does not supply it, so this is an assumption, not a measurement"
        )


class MissingCornerMass(ValueError):
    """The caller did not supply a corner mass, so there is nothing to compute with."""

    def __init__(self, missing: Tuple[str, ...], context: str = "") -> None:
        self.missing = missing
        self.context = context
        named = " and ".join(_FIELD_NAMES.get(name, name) for name in missing)
        where = f" for {context}" if context else ""
        super().__init__(
            f"the vehicle does not supply {named}{where}; "
            "SuspensionLab will not invent a corner mass"
        )


def _read(params: Mapping[str, Any], name: str) -> float | None:
    value = params.get(name)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0.0 else None


def resolve_corner_masses_with_source(
    params: Mapping[str, Any] | None, *, context: str = ""
) -> CornerMassResolution:
    """Return the per-corner masses to calculate with, naming any that were assumed.

    A supplied positive value is used as given. A missing one falls back to the class-typical
    value and is listed in `assumed`, so every caller can say so wherever the number appears.
    """
    source: Mapping[str, Any] = params or {}
    assumed = []
    values = {}
    for name in ("m_s", "m_u"):
        supplied = _read(source, name)
        if supplied is None:
            assumed.append(name)
            values[name] = CLASS_TYPICAL_CORNER_MASS[name]
        else:
            values[name] = supplied
    return CornerMassResolution(m_s=values["m_s"], m_u=values["m_u"], assumed=tuple(assumed))


def resolve_corner_masses(
    params: Mapping[str, Any] | None, *, context: str = ""
) -> Tuple[float, float]:
    """Return (sprung, unsprung) mass per corner in kg.

    Values the caller supplies are used; anything missing is the class-typical assumption.
    Use `resolve_corner_masses_with_source` when the assumption has to be shown to a reader.
    """
    r = resolve_corner_masses_with_source(params, context=context)
    return r.m_s, r.m_u
