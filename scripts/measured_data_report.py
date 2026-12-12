#!/usr/bin/env python3
"""Compare a measured-data pytest run with the committed work list.

    python scripts/measured_data_report.py select
        print the test files that read a data/ artifact or the Stanford dataset (one per line)
    python scripts/measured_data_report.py report --junit FILE [--worklist FILE] [--github-output FILE]
        write the step summary and the headline, and print one verdict line

A listed test that still fails is KNOWN. A failing test that is not listed is NEW. A listed
test that now passes is FIXED and must be removed from the list. A listed test that did not
run (skipped or absent) is NOT RUN. NEW, FIXED and NOT RUN make the verdict 'attention', which
turns the reporting job red. KNOWN alone does not: the job's name carries the count instead.
Nothing here edits an expected value or the work list.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKLIST = ROOT / "tests" / "measured_data_worklist.json"

# Order is the order of the summary. "unclassified" is its own category on purpose: it must look unfinished.
CATEGORIES = [
    ("unclassified", "UNCLASSIFIED: nobody has yet shown whether this is a stale pin or a defect"),
    ("open_unexplained", "OPEN: moved and the mechanism is not explained"),
    ("hardcode_defect", "HARDCODE: the check compares against a copied literal"),
    ("stale_pin_with_finding", "STALE PIN WITH A FINDING: the pin is old, and the move itself needs a decision"),
    ("stale_pin_decision_pending", "STALE PIN, DECISION PENDING"),
    ("missing_artifact_no_producer", "CANNOT BE CLEARED BY FIXING A NUMBER: asserts against an artifact no script in the repo can build"),
]
CAT_KEYS = [k for k, _ in CATEGORIES]

_DATA = re.compile(r"""["']((?:/tmp/sl/)?data/[A-Za-z0-9_./-]+\.(?:json|csv|db))["']""")
_BARE = re.compile(r"""["'](phase[0-9a-z_]+\.(?:json|csv))["']""")


def select_files() -> list[str]:
    out = []
    for f in sorted((ROOT / "tests").rglob("test_*.py")):
        text = f.read_text(encoding="utf-8", errors="ignore")
        if _DATA.search(text) or _BARE.search(text) or "stanford" in text.lower():
            out.append(str(f.relative_to(ROOT)))
    return out


def nodeid(classname: str, name: str) -> str:
    parts = classname.split(".")
    # tests.test_x or tests.test_x.TestClass
    mod = []
    for i, p in enumerate(parts):
        mod.append(p)
        if p.startswith("test_"):
            path = "/".join(mod) + ".py"
            rest = parts[i + 1:]
            return "::".join([path, *rest, name])
    return "::".join([classname, name])


def read_junit(path: Path) -> dict[str, str]:
    """nodeid -> passed | failed | skipped"""
    result: dict[str, str] = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        nid = nodeid(case.get("classname", ""), case.get("name", ""))
        if case.find("failure") is not None or case.find("error") is not None:
            result[nid] = "failed"
        elif case.find("skipped") is not None:
            result[nid] = "skipped"
        else:
            result[nid] = "passed"
    return result


def compare(results: dict[str, str], worklist: list[dict]):
    listed = {w["id"]: w for w in worklist}
    known, fixed, not_run = [], [], []
    for wid, w in listed.items():
        status = results.get(wid)
        if status == "failed":
            known.append(w)
        elif status == "passed":
            if not w.get("only_after_pr151"):
                fixed.append(w)
        else:
            if not w.get("only_after_pr151"):
                not_run.append(w)
    new = sorted(n for n, s in results.items() if s == "failed" and n not in listed)
    return known, new, fixed, not_run


# The number of unlisted failures this check is allowed to accept. It is zero, and it is written
# down as a number rather than left implicit in a boolean so that widening it is a visible edit to
# one constant instead of a change nobody notices. The workflow header used to claim an allowance
# of five while this file had none: the header said five were tolerated, the code failed on the
# first one, and the check was red on every run until everyone learned to read past it. A tolerance
# that is declared in one place and executed in another is worse than no tolerance.
#
# The tolerated state is the work list itself: 23 known, 13 of them unclassified. Green means the
# run completed, every listed test still fails as listed, and nothing outside the list fails.
NEW_ALLOWANCE = 0


def render(results, worklist, known, new, fixed, not_run) -> tuple[str, str, str]:
    by_cat = {k: [w for w in known if w["category"] == k] for k in CAT_KEYS}
    n_known, n_unc = len(known), len(by_cat["unclassified"])
    n_cannot = len(by_cat["missing_artifact_no_producer"])
    counts = {s: sum(1 for v in results.values() if v == s) for s in ("passed", "failed", "skipped")}
    head = f"{n_known} known ({n_unc} unclassified), {len(new)} new"
    if fixed:
        head += f", {len(fixed)} fixed to remove"
    if not_run:
        head += f", {len(not_run)} not run"
    verdict = "attention" if (len(new) > NEW_ALLOWANCE or fixed or not_run) else "ok"

    L = [f"# Measured data: {head}", ""]
    L.append(f"Run: {len(results)} tests, {counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped.")
    L.append("")
    if new:
        L += ["## NEW failures (not on the work list). Something moved that nobody has looked at.", ""]
        L += [f"- `{n}`" for n in new] + [""]
    if fixed:
        L += ["## FIXED (now passing). Remove these from tests/measured_data_worklist.json.", ""]
        L += [f"- `{w['id']}`" for w in fixed] + [""]
    if not_run:
        L += ["## NOT RUN (on the work list but skipped or absent). The dataset step or the producers did not deliver.", ""]
        L += [f"- `{w['id']}`" for w in not_run] + [""]
    L += ["## Work list: still failing", ""]
    L.append(f"{n_known} failing of {len(worklist)} listed. **{n_unc} of them are unclassified.** "
             f"{n_cannot} cannot be cleared by fixing a number. The green state of this check does not mean the list is understood.")
    L.append("")
    for key, title in CATEGORIES:
        items = by_cat[key]
        if not items:
            continue
        L += [f"### {title} ({len(items)})", "", "| test | pinned | measured | note |", "|---|---|---|---|"]
        for w in items:
            L.append(f"| `{w['id']}` | {w.get('pinned','')} | {w.get('measured','')} | {w.get('note','')} |")
        L.append("")
    L += ["Source of the pinned and measured values: CI runs of PR 144 and PR 151 (see the worklist `source` field). "
          "No expected value was changed to build this list.", ""]
    return head, verdict, "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("select")
    r = sub.add_parser("report")
    r.add_argument("--junit", required=True)
    r.add_argument("--worklist", default=str(DEFAULT_WORKLIST))
    r.add_argument("--github-output")
    r.add_argument("--summary-out")
    args = ap.parse_args()

    if args.cmd == "select":
        print("\n".join(select_files()))
        return 0

    junit = Path(args.junit)
    if not junit.exists():
        print("::error::no junit file: the measured-data pytest step did not produce a report")
        return 2
    results = read_junit(junit)
    if not results:
        print("::error::junit file has no test cases")
        return 2
    data = json.loads(Path(args.worklist).read_text(encoding="utf-8"))
    worklist = data["entries"]
    bad = [w["id"] for w in worklist if w.get("category") not in CAT_KEYS]
    if bad:
        print(f"::error::worklist entries with an unknown category: {bad}")
        return 2
    known, new, fixed, not_run = compare(results, worklist)
    head, verdict, md = render(results, worklist, known, new, fixed, not_run)
    summary = args.summary_out or os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(md + "\n")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            fh.write(f"headline={head}\nverdict={verdict}\n")
    print(f"{head} | verdict={verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
