#!/usr/bin/env python3
"""Wave 8: make a clean clone honest about its test fixtures.

    python scripts/ci_generate_fixtures.py --report   # table + counts, always exit 0
    python scripts/ci_generate_fixtures.py --check    # exit 1 if a non-external artifact is missing
    python scripts/ci_generate_fixtures.py --run      # run the producers, then check

`--run` executes the phase producer scripts that own the missing artifacts. It
cannot manufacture licensed external datasets and will not pretend to: those are
reported as EXTERNAL_DATASET and the tests that need them skip with a reason.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.artifacts import ARTIFACT_CLASSES, EXTERNAL_DATASET, discover  # noqa: E402


def report(artifacts) -> int:
    by_kind = {k: [] for k in ARTIFACT_CLASSES}
    for a in artifacts:
        by_kind.setdefault(a.kind, []).append(a)
    missing_non_external = 0
    for kind, items in by_kind.items():
        if not items:
            continue
        missing = [a for a in items if not a.exists]
        print(f"{kind}: {len(items)} declared, {len(missing)} missing")
        for a in missing:
            print(f"  MISSING {a.path}  <- {a.producer or '(no producer script found)'}")
        if kind != EXTERNAL_DATASET:
            missing_non_external += len(missing)
    print(f"total: {len(artifacts)} declared, {sum(1 for a in artifacts if not a.exists)} missing")
    return missing_non_external


def run_producers(artifacts) -> None:
    scripts = sorted({a.producer for a in artifacts if a.producer and not a.exists})
    if not scripts:
        print("nothing to generate: every artifact with a producer is present")
        return
    for script in scripts:
        print(f"-> running {script}")
        result = subprocess.run([sys.executable, script], cwd=ROOT)
        print(f"   exit {result.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()

    artifacts = discover()
    if args.run:
        run_producers(artifacts)
        artifacts = discover()
    missing = report(artifacts)
    if args.check and missing:
        print(f"FAIL: {missing} non-external artifact(s) missing; run with --run or commit the frozen JSON")
        return 1
    if args.check:
        print("OK: every non-external artifact is present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
