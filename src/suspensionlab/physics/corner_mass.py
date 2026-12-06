"""Corner masses come from the vehicle or the call fails. The app does not invent them.

Nine services used to fill a missing corner mass with a literal: 45.0 kg unsprung in seven
of them, 40.0 in two and 35.0 in one, and a sprung mass of 320.0, 350.0 or 300.0 kg. Those
numbers are not measurements and they were not labelled, and one of them decides a
pass/fail verdict the app shows (the tire-lift constraint in `experiment_service`). A car
told it passes a contact-patch constraint it does not pass is a setup somebody ships.

A caller either supplies the mass or learns which input is missing.
"""
from __future__ import annotations

from typing import Any, Mapping, Tuple

_FIELD_NAMES = {
    "m_s": "sprung mass per corner (m_s)",
    "m_u": "unsprung mass per corner (m_u)",
}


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


def resolve_corner_masses(
    params: Mapping[str, Any] | None, *, context: str = ""
) -> Tuple[float, float]:
    """Return (sprung, unsprung) mass per corner in kg, or raise MissingCornerMass.

    Both masses must be present and positive. There is no default: a quarter-car model
    with an invented unsprung mass produces frequencies, loads and pass/fail verdicts
    that look like answers.
    """
    source: Mapping[str, Any] = params or {}
    missing = tuple(name for name in ("m_s", "m_u") if _read(source, name) is None)
    if missing:
        raise MissingCornerMass(missing, context=context)
    return _read(source, "m_s"), _read(source, "m_u")
