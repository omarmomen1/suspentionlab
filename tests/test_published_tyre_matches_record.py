"""The published reference tyre has to be the published tyre.

`ref-pac2006-235-60r16` is the one tyre in this repository whose numbers are somebody else's
published values. `docs/validation/published-tyre-235-60r16.md` records the comparison of the
three published copies; this test compares the coefficients the code actually ships against that
record, key by key, so the claim "these are published coefficients" cannot rot into "these were
published coefficients once".

It also pins the one place the three copies disagree. The code follows the two that agree
(Adams and the transcription); a third copy prints a different unloaded radius. If the shipped
value ever moves to the odd one out, or a second key starts to differ, this fails.
"""

import pathlib
import re

import pytest

from suspensionlab.apexsim.tire_model import _PAC2006_235_60R16 as SHIPPED

DOC = pathlib.Path(__file__).resolve().parents[1] / "docs" / "validation" / "published-tyre-235-60r16.md"

#: The one key the three published copies do not agree on, and the value the code takes.
KNOWN_DIVERGENCE = {"UNLOADED_RADIUS": 0.344}


def _recorded() -> dict[str, list[float]]:
    rows: dict[str, list[float]] = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        key = cells[0].strip("`")
        values = []
        for cell in cells[1:4]:
            try:
                values.append(float(cell))
            except ValueError:
                continue
        if values:
            rows[key] = values
    return rows


def test_the_document_records_the_keys_the_model_reads():
    recorded = _recorded()
    assert len(recorded) >= 50, "the comparison table lost its rows"
    missing = sorted(k for k in recorded if k not in SHIPPED)
    assert missing == [], f"documented keys the model does not ship: {missing}"


def test_shipped_coefficients_match_the_published_copies():
    recorded = _recorded()
    wrong = []
    for key, values in recorded.items():
        if key in KNOWN_DIVERGENCE:
            continue
        for v in values:
            if abs(v - SHIPPED[key]) > 1e-9 * max(1.0, abs(v)):
                wrong.append((key, SHIPPED[key], v))
    assert wrong == [], f"shipped values differ from the published record: {wrong}"


def test_the_one_documented_divergence_is_still_the_only_one():
    recorded = _recorded()
    diverging = {
        key for key, values in recorded.items()
        if any(abs(v - SHIPPED[key]) > 1e-9 * max(1.0, abs(v)) for v in values)
    }
    assert diverging == set(KNOWN_DIVERGENCE), (
        "the copies now disagree on a different set of keys than the record says: "
        f"{sorted(diverging)}"
    )
    # And the code takes the value the two agreeing copies print.
    assert SHIPPED["UNLOADED_RADIUS"] == pytest.approx(KNOWN_DIVERGENCE["UNLOADED_RADIUS"])
