#!/usr/bin/env python3
"""Fail when the Evidence Graph suites were allowed not to run on PostgreSQL.

``tests/conftest.py::pg_session`` skips when the configured database is not
PostgreSQL. That is right on a developer machine: raising would block the whole
suite for anyone without a local server, and the skip prints a specific reason.
It is not right in CI, where the shard job provides ``postgres:16-alpine`` and
sets ``DATABASE_URL`` to it. A run that lost that service would be
green-with-skips over the integer/varchar divergence these four modules exist to
catch - the silent pass they replaced, in a politer costume.

This reads the shards' junit XML and fails if:

  * any test in one of the four modules carries the "requires PostgreSQL" skip
    reason, or
  * a module contributed no test case at all, so a renamed or uncollected module
    cannot pass this by being absent.

The fixture's own behaviour is deliberately unchanged: this answers "did CI
actually exercise these", not "can they run without Postgres".
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MODULES = (
    "tests/test_phase4_1_evidence_graph_schema.py",
    "tests/test_phase4_2_evidence_graph_traversal.py",
    "tests/test_phase4_3_historical_backfill.py",
    "tests/test_phase4_4_ui_e2e_integration.py",
)

SKIP_MARKER = "requires PostgreSQL"


def dotted(module: str) -> str:
    """tests/test_x.py -> tests.test_x"""
    return module.removesuffix(".py").replace("/", ".")


def owning_module(classname: str) -> str | None:
    """Map a junit classname onto one of MODULES, or None."""
    for module in MODULES:
        root = dotted(module)
        if classname == root or classname.startswith(root + "."):
            return module
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("junit", nargs="+", type=Path, help="junit XML files from the shards")
    args = ap.parse_args(argv)

    skipped: list[str] = []
    ran: dict[str, int] = {m: 0 for m in MODULES}

    for path in args.junit:
        if not path.exists():
            print(f"::error::no junit file at {path}", file=sys.stderr)
            return 1
        for case in ET.parse(path).getroot().iter("testcase"):
            module = owning_module(case.get("classname", ""))
            if module is None:
                continue
            nodeid = f"{case.get('classname')}::{case.get('name')}"
            skip_el = case.find("skipped")
            if skip_el is not None:
                message = " ".join(
                    filter(None, [skip_el.get("message", ""), (skip_el.text or "")])
                )
                if SKIP_MARKER in message:
                    skipped.append(f"{nodeid} ({path.name})")
                continue
            ran[module] += 1

    problems: list[str] = []
    if skipped:
        problems.append(
            f"{len(skipped)} Evidence Graph test(s) were skipped because the database "
            "was not PostgreSQL:"
        )
        problems.extend(f"  {n}" for n in skipped)
    absent = [m for m, n in ran.items() if n == 0]
    if absent:
        problems.append(
            "these modules contributed no test that ran, so the guard cannot see them:"
        )
        problems.extend(f"  {m}" for m in absent)

    if problems:
        for line in problems:
            print(line)
        print(
            "\npg_session skips when DATABASE_URL is not PostgreSQL. In this job the "
            "service is provided, so a skip here means CI lost it and these suites did "
            "not exercise the Postgres-only divergence they exist for."
        )
        return 1

    total = sum(ran.values())
    print(
        f"{total} Evidence Graph test(s) ran on PostgreSQL across {len(MODULES)} modules "
        "and none skipped for the PostgreSQL reason."
    )
    for module in MODULES:
        print(f"  {ran[module]:>3}  {module}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
