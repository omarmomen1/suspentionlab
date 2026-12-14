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


def _recorded_status_line(name: str) -> str:
    text = (ROOT / name).read_text(encoding="utf-8")
    lines = [l for l in text.splitlines() if "as recorded" in l and "PASS WITH FINDINGS" in l]
    assert lines, f"{name} no longer records the status it is retained for"
    return lines[0]


def test_the_recorded_status_is_dated_by_this_document_not_by_the_run() -> None:
    """The status line says all three facts, and the producer does not keep a second copy.

    The line used to read "as recorded on 2026-09-23", which reads as though a record from that
    date exists. None does: the documents were committed on 2026-12-07, the 2026-09-23 timestamp
    is the run's own, and the artifact bytes were never stored. A reader cannot tell those apart
    unless the line says which date is which.
    """
    for name in ("docs/phase3e_blind_validation_report.md", "docs/phase3e_epistemic_validation_matrix.md"):
        line = _recorded_status_line(name)
        assert "2026-12-07" in line, f"{name} does not say when the status was recorded: {line}"
        assert "2026-09-23" in line, f"{name} does not name the run the status describes: {line}"
        assert "never stored" in line, f"{name} does not say the artifact bytes were never stored: {line}"

    producer = (ROOT / "scripts" / "run_phase3e_blind_validation.py").read_text(encoding="utf-8")
    assert "PASS WITH FINDINGS" not in producer, (
        "scripts/run_phase3e_blind_validation.py hardcodes the recorded status again; the documents "
        "are the only place it may live"
    )


def test_the_two_phase_3e_documents_carry_the_retirement() -> None:
    for name in ("docs/phase3e_blind_validation_report.md", "docs/phase3e_epistemic_validation_matrix.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "RETIRED / UNVERIFIABLE" in text, f"{name} does not carry the retirement"
