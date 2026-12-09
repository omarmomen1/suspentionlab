"""Phase 3E blind validation is retired, and no live surface may claim it passed.

Decision 16 (auditor ruling, 9 December 2026): Phase 3E is RETIRED / UNVERIFIABLE. The baseline
it measured cannot be reproduced - 9 of the 11 integrity-ledger entries no longer match, the
artifacts embed generation timestamps, and the original bytes were never stored - so citing it as
a current pass would put a claim behind Rule 1 and Rule 4 that nothing can check.

This guard keeps the words from coming back. A line that names Phase 3E and also claims a pass
must carry the retirement on the same line, or say it is a historical record.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = ("docs", "scripts", "src", "frontend")
SUFFIXES = {".md", ".py", ".ts", ".tsx"}
CLAIM = re.compile(r"PASS WITH FINDINGS|PASSED|VALIDATED")
RETIREMENT = re.compile(r"RETIRED|historical|as recorded", re.IGNORECASE)
NAMES_3E = re.compile(r"phase[\s_-]?3e|\b3E\b", re.IGNORECASE)


def _live_surfaces() -> list[Path]:
    out: list[Path] = []
    for d in SCAN_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.suffix in SUFFIXES and "node_modules" not in p.parts:
                out.append(p)
    return out


def _offending_lines() -> list[str]:
    bad: list[str] = []
    for path in _live_surfaces():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if NAMES_3E.search(line) and CLAIM.search(line) and not RETIREMENT.search(line):
                bad.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
    return bad


def test_no_live_surface_claims_phase_3e_passed() -> None:
    bad = _offending_lines()
    assert not bad, (
        "Phase 3E is RETIRED / UNVERIFIABLE (Decision 16). These lines still claim a pass:\n  "
        + "\n  ".join(bad)
    )


def test_the_two_phase_3e_documents_carry_the_retirement() -> None:
    for name in ("docs/phase3e_blind_validation_report.md", "docs/phase3e_epistemic_validation_matrix.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "RETIRED / UNVERIFIABLE" in text, f"{name} does not carry the retirement"
