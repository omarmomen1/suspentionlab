#!/usr/bin/env python3
"""The page ledger: what backs every number a studio page shows.

``frontend/lib/pageProvenance.json`` is the single source. The app renders it as a strip under
each page title, and this script turns it into ``docs/validation/page-number-ledger.md`` so the
document and the app cannot drift.

    python scripts/validation/page_ledger.py            # write the markdown ledger
    python scripts/validation/page_ledger.py --check    # exit 1 on any gap in the ledger

``--check`` fails on four things, all of them things a reader would otherwise have to trust:

  MISSING   a page renders StudioShell and has no entry
  ORPHAN    an entry names a page that no longer renders StudioShell
  EMPTY     an entry with no verdict line, no basis where it claims a check, no gap where it
            says the numbers are a model
  OVERCLAIM an entry that says "measured" while naming no check

It cannot tell whether an entry's words are true. It can only stop the ledger from being
incomplete, and stop a page from claiming a check it never names.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "frontend" / "lib" / "pageProvenance.json"
APP = ROOT / "frontend" / "app"
LEDGER = ROOT / "docs" / "validation" / "page-number-ledger.md"

VERDICTS = ("measured", "mixed", "assumed", "yours", "derived", "record")
_PAGE_ID = re.compile(r'\bpageId="([a-z0-9-]+)"')


def studio_pages() -> dict[str, str]:
    """pageId -> the file that renders it."""
    out: dict[str, str] = {}
    for path in sorted(APP.rglob("page.tsx")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "StudioShell" not in text:
            continue
        for page_id in _PAGE_ID.findall(text):
            out.setdefault(page_id, str(path.relative_to(ROOT)))
    return out


def load() -> dict[str, dict]:
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    return data["pages"]


def check() -> list[str]:
    problems: list[str] = []
    pages = studio_pages()
    entries = load()

    for page_id, where in pages.items():
        if page_id not in entries:
            problems.append(f"MISSING   {page_id} ({where}) renders StudioShell with no ledger entry")
    for page_id in entries:
        if page_id not in pages:
            problems.append(f"ORPHAN    {page_id} has a ledger entry but no page renders it")

    for page_id, e in entries.items():
        verdict = e.get("verdict")
        if verdict not in VERDICTS:
            problems.append(f"EMPTY     {page_id}: verdict {verdict!r} is not one of {VERDICTS}")
            continue
        if not (e.get("line") or "").strip():
            problems.append(f"EMPTY     {page_id}: no verdict line")
        basis = e.get("basis") or []
        assumed = e.get("assumed") or []
        gap = e.get("gap")
        if verdict in ("measured", "mixed") and not basis:
            problems.append(f"OVERCLAIM {page_id}: says {verdict!r} and names no check")
        if verdict == "assumed" and not assumed:
            problems.append(f"EMPTY     {page_id}: says 'assumed' and names nothing assumed")
        if verdict != "record" and not gap:
            problems.append(f"EMPTY     {page_id}: no gap-closing measurement, and it is not a record page")
        if gap and not (gap.get("data") and gap.get("where")):
            problems.append(f"EMPTY     {page_id}: gap needs both the data and where it comes from")
    return problems


def _cell(text: str) -> str:
    return text.replace("|", "\\|").strip()


def render() -> str:
    entries = load()
    pages = studio_pages()
    order = sorted(entries)
    lines = [
        "# Page number ledger",
        "",
        "What every studio page's numbers are checked against, generated from",
        "`frontend/lib/pageProvenance.json` by `scripts/validation/page_ledger.py`. The app renders",
        "the same entries as a strip under each page title, so this file is the document of what",
        "the product says about itself, not a separate claim.",
        "",
        "Verdicts: **measured** a headline number is checked against measured data we hold;",
        "**mixed** some numbers checked, the rest a model on assumed inputs; **assumed** nothing",
        "measured behind it; **yours** computed from data the user supplied; **derived** a",
        "downstream calculation over another page's output; **record** no physics numbers.",
        "",
        f"{len(entries)} pages, {len(pages)} rendering the studio shell.",
        "",
        "| page | verdict | what backs it | assumed | gap closes with |",
        "|---|---|---|---|---|",
    ]
    for page_id in order:
        e = entries[page_id]
        basis = "; ".join(e.get("basis") or []) or e.get("line", "")
        assumed = ", ".join(e.get("assumed") or []) or "-"
        gap = e.get("gap")
        close = f"{gap['data']} ({gap['where']})" if gap else "-"
        lines.append(
            f"| `{page_id}` | {e['verdict']} | {_cell(basis)} | {_cell(assumed)} | {_cell(close)} |"
        )

    defects = [(p, e["defect"]) for p, e in entries.items() if e.get("defect")]
    if defects:
        lines += ["", "## Numbers that are wrong today", ""]
        for page_id, defect in defects:
            lines.append(f"- `{page_id}`: {defect}")

    measured = [p for p, e in entries.items() if e["verdict"] in ("measured", "mixed")]
    lines += [
        "",
        "## What is left",
        "",
        f"{len(measured)} of {len(entries)} pages carry at least one number checked against measured",
        "data. Every other page is a model on assumed inputs and says so in the app. The four",
        "datasets we hold cover one road car (Stanford Golf at Thunderhill), one road tyre (KIT",
        "inner drum, 205/55 R17), one FSAE car (PoliTo SC24, published thesis figures) and one",
        "published coefficient set (Pacejka 235/60 R16). None of them covers a GT3 car, an aero",
        "map, a damper curve, hardpoint geometry or per-wheel loads, which is why those pages",
        "stay labelled rather than validated.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 on any gap in the ledger")
    ap.add_argument("--out", type=pathlib.Path, default=LEDGER)
    args = ap.parse_args(argv)

    problems = check()
    for p in problems:
        print(p, file=sys.stderr)
    if args.check:
        if problems:
            print(f"page ledger: {len(problems)} problem(s)", file=sys.stderr)
            return 1
        print(f"page ledger: {len(load())} entries, no gaps")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(), encoding="utf-8")
    print(f"wrote {args.out.relative_to(ROOT)}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
