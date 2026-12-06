"""ISO 2631-1 Annex C comfort reactions, in one place.

Before this module the repository carried four different tables for the same
question, so the same run could read "FAIRLY UNCOMFORTABLE" on one page and
"UNCOMFORTABLE" in the PDF. This module is the single table, transcribed from
the standard.

Source: ISO 2631-1:1997 Annex C (Table C.1), as reproduced in the Hexagon Adams
Car Ride user guide (2021.4), "Guidance for comfort":

    less than 0.315 m/s2        not uncomfortable
    0.315 to 0.63 m/s2          a little uncomfortable
    0.5 to 1 m/s2               fairly uncomfortable
    0.8 to 1.6 m/s2             uncomfortable
    1.25 to 2.5 m/s2            very uncomfortable
    greater than 2 m/s2         extremely uncomfortable

The ranges overlap deliberately: the standard states that reactions at a given
magnitude vary with expectation, trip duration and activity. So this module
reports every band that contains the value, and a headline that is the most
severe of them. Do not "fix" the overlap by inventing non-overlapping cut
points: that would be a different table.

Scope: the standard applies the table to the overall weighted RMS acceleration
on the seat or floor (Wk for vertical). It does not rate sprung-mass
acceleration in the abstract, so a caller using a body-acceleration proxy is
reporting an indication, not a rating.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

# (low, high, label). None means unbounded on that side.
BANDS: Tuple[Tuple[Optional[float], Optional[float], str], ...] = (
    (None, 0.315, "not uncomfortable"),
    (0.315, 0.63, "a little uncomfortable"),
    (0.5, 1.0, "fairly uncomfortable"),
    (0.8, 1.6, "uncomfortable"),
    (1.25, 2.5, "very uncomfortable"),
    (2.0, None, "extremely uncomfortable"),
)

SOURCE = "ISO 2631-1:1997 Annex C (Table C.1)"
APPLIES_TO = "Wk-weighted RMS acceleration at the seat or floor, not sprung-mass acceleration in the abstract"


def comfort_bands(a_w: Optional[float]) -> List[str]:
    """Every ISO band that contains this value, mildest first. Empty for no value."""
    if a_w is None or a_w != a_w:  # None or NaN
        return []
    out: List[str] = []
    for low, high, label in BANDS:
        if low is not None and a_w < low:
            continue
        if high is not None and a_w > high:
            continue
        out.append(label)
    return out


def comfort_band(a_w: Optional[float]) -> Dict[str, object]:
    """The headline reaction, the bands that also apply, and what the table is about."""
    applicable = comfort_bands(a_w)
    if not applicable:
        return {
            "label": None,
            "applicable": [],
            "overlaps": True,
            "source": SOURCE,
            "applies_to": APPLIES_TO,
            "note": "No value supplied: nothing to classify.",
        }
    return {
        "label": applicable[-1],
        "applicable": applicable,
        "overlaps": len(applicable) > 1,
        "source": SOURCE,
        "applies_to": APPLIES_TO,
        "note": (
            "ISO 2631-1 Annex C ranges overlap on purpose; this value sits in "
            + ", ".join(applicable)
            + ". The headline is the most severe band that contains it."
        ),
    }


def comfort_label_upper(a_w: Optional[float]) -> str:
    """Headline reaction in the upper-case form the quarter-car ribbon has always used."""
    label = comfort_band(a_w)["label"]
    return str(label).upper() if label else "NO VALUE"
