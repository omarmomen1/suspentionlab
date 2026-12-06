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

The one case that is refused is a supplied mass that cannot be a mass: -300 kg, 0 kg, NaN,
or a string that is not a number. That is a wrong input rather than a missing one, and
replacing it with a class-typical 300 kg would show the caller a number they never gave and
could not see was not theirs.
"""
from __future__ import annotations

import math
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


class NonPhysicalCornerMass(ValueError):
    """A corner mass was supplied and is not a positive, finite number.

    This is the one case where the app refuses instead of assuming. An absent mass is an
    input the vehicle record does not have, and a labelled class-typical value is a fair
    answer to it. A supplied -300 kg or 0 kg is not missing, it is wrong, and quietly
    replacing it with 300 kg would put a number on the page that the caller never gave and
    cannot see.
    """

    def __init__(self, field_name: str, value: Any, context: str = "") -> None:
        self.field = field_name
        self.value = value
        self.context = context
        named = _FIELD_NAMES.get(field_name, field_name)
        where = f" for {context}" if context else ""
        super().__init__(
            f"{named}{where} must be a strictly positive value; "
            f"the supplied value is {value!r}. SuspensionLab will not replace a mass you "
            "supplied with a class-typical one"
        )


_ABSENT = object()


def _read(params: Mapping[str, Any], name: str, context: str = "") -> float | None:
    """The supplied mass, or None when the caller supplied none.

    Raises `NonPhysicalCornerMass` when a value is present and cannot be a mass.
    """
    value = params.get(name, _ABSENT)
    if value is None or value is _ABSENT:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise NonPhysicalCornerMass(name, value, context) from None
    if not math.isfinite(number) or number <= 0.0:
        raise NonPhysicalCornerMass(name, value, context)
    return number


def resolve_corner_masses_with_source(
    params: Mapping[str, Any] | None, *, context: str = ""
) -> CornerMassResolution:
    """Return the per-corner masses to calculate with, naming any that were assumed.

    A supplied positive value is used as given. A missing one falls back to the class-typical
    value and is listed in `assumed`, so every caller can say so wherever the number appears.
    A supplied value that cannot be a mass raises `NonPhysicalCornerMass`: that is a wrong
    input, not a missing one, and it is never replaced by an assumption.
    """
    source: Mapping[str, Any] = params or {}
    assumed = []
    values = {}
    for name in ("m_s", "m_u"):
        supplied = _read(source, name, context)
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
