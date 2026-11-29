"""SL-14: numeric claims in AI prose must be traceable to a computed value.

The live AI Engineer invented "2050 N/mm" and "90.0 s" and the response carried
them as if they were sourced. This module extracts numeric claims from the
narrative and marks any number that does not appear in the deterministic
physics result as UNVERIFIED, so the UI can badge it instead of trusting it.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_.])(-?\d+(?:\.\d+)?)\s*(N/mm|N/m|N·s/m|Ns/m|kg|mm|Hz|s\b|G\b|%|deg)?")

STATUS_SOURCED = "SOURCED"
STATUS_PARTIAL = "PARTIALLY_UNSOURCED"
STATUS_NONE = "NO_NUMERIC_CLAIMS"
STATUS_UNSOURCED = "UNSOURCED"


def _collect_sourced_values(payload: Any, out: set[str]) -> None:
    """Walk the deterministic result and collect every number as a string."""
    if isinstance(payload, dict):
        for value in payload.values():
            _collect_sourced_values(value, out)
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            _collect_sourced_values(value, out)
    elif isinstance(payload, bool):
        return
    elif isinstance(payload, (int, float)):
        out.add(f"{float(payload):g}")
        out.add(f"{float(payload):.1f}")
        out.add(f"{float(payload):.2f}")
    elif isinstance(payload, str):
        # Numbers inside strings (units in the result) are also legitimate sources.
        for match in re.findall(r"-?\d+(?:\.\d+)?", payload):
            out.add(match)


def _is_sourced(number_text: str, sourced: set[str]) -> bool:
    if number_text in sourced:
        return True
    try:
        value = float(number_text)
    except ValueError:
        return False
    for candidate in sourced:
        try:
            if abs(float(candidate) - value) <= max(1e-9, abs(value) * 0.01):
                return True
        except ValueError:
            continue
    return False


def annotate_numeric_claims(
    texts: Iterable[Optional[str]],
    deterministic_result: Any,
) -> dict:
    """Return the provenance verdict for the narrative strings supplied."""
    sourced: set[str] = set()
    _collect_sourced_values(deterministic_result, sourced)

    claims: list[dict] = []
    for text in texts:
        if not text:
            continue
        for match in _NUMBER_RE.finditer(text):
            number_text, unit = match.group(1), (match.group(2) or "").strip()
            claims.append(
                {
                    "value": number_text,
                    "unit": unit,
                    "context": text[max(0, match.start() - 40): match.end() + 40].strip(),
                    "status": STATUS_SOURCED if _is_sourced(number_text, sourced) else STATUS_UNSOURCED,
                }
            )

    if not claims:
        return {"status": STATUS_NONE, "claims": [], "unsourced_count": 0}

    unsourced = [c for c in claims if c["status"] == STATUS_UNSOURCED]
    if not unsourced:
        status = STATUS_SOURCED
    elif len(unsourced) == len(claims):
        status = STATUS_UNSOURCED
    else:
        status = STATUS_PARTIAL
    return {
        "status": status,
        "claims": claims,
        "unsourced_count": len(unsourced),
    }
