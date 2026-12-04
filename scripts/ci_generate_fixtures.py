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

from tests.artifacts import ARTIFACT_CLASSES, EXTERNAL_DATASET, STANFORD_CSV, discover  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from producer_order import MANIFEST_RULE, expand_dependencies, order_producers  # noqa: E402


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
            print(f"  MISSING {a.path}  <- {a.producer or '(no producer script found)'}  [{a.blocker or 'generatable'}]")
        if kind != EXTERNAL_DATASET:
            missing_non_external += len(missing)
    print(f"total: {len(artifacts)} declared, {sum(1 for a in artifacts if not a.exists)} missing")
    absent = [a for a in artifacts if not a.exists]
    print(f"missing and generatable from a clean clone: {sum(1 for a in absent if a.generatable)}")
    print(f"missing, producer needs {STANFORD_CSV}: {sum(1 for a in absent if a.blocker.startswith('producer'))}")
    print(f"missing, no producer script in the repo: {sum(1 for a in absent if a.blocker == 'no producer script in the repo')}")
    print(f"missing, external dataset: {sum(1 for a in absent if a.blocker.startswith('external'))}")
    return missing_non_external


def run_producers(artifacts) -> None:
    missing = [a for a in artifacts if a.producer and not a.exists]
    blocked = sorted({a.producer for a in missing if not a.generatable})
    for script in blocked:
        print(f"-> not running {script}: it needs {STANFORD_CSV}, which is not in the repo (the freeze scripts would also rewrite tracked docs/ manifests without it)")
    # Dependency order, not alphabetical. Alphabetical put run_phase3c1_integrity_audit.py
    # before the run_phase3c_multimaneuver_validation.py that writes the results JSON it
    # opens, so the chain failed on its first link and every artifact downstream stayed
    # missing. See scripts/producer_order.py for the edges and for the manifest cycle rule.
    scripts = order_producers(expand_dependencies({a.producer for a in missing if a.generatable}))
    # freeze_* scripts rewrite tracked docs/ manifests, so CI never runs them, with or without the dataset.
    refused = [x for x in scripts if Path(x).name.startswith("freeze_")]
    for script in refused:
        print(f"-> refusing {script}: freeze scripts overwrite tracked docs/ manifests and never run here")
    scripts = [x for x in scripts if x not in refused]
    if not scripts:
        print("nothing to generate: no missing artifact has a producer that can run from a clean clone")
        return
    print(f"producer order ({len(scripts)} scripts): {scripts}")
    print(f"manifest rule: {MANIFEST_RULE}")
    for script in scripts:
        print(f"-> running {script}")
        result = subprocess.run([sys.executable, script], cwd=ROOT)
        print(f"   exit {result.returncode}")
    guard_tracked_files()


def git_lines(*args: str) -> list[str]:
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout
    return [line for line in out.splitlines() if line]


def guard_tracked_files() -> None:
    """A producer may only write gitignored paths. Revert and name any tracked file it touched."""
    touched = git_lines("diff", "--name-only")
    print(f"tracked files modified by producers: {len(touched)}")
    for path in touched:
        print(f"   REVERTING {path}")
    if touched:
        subprocess.run(["git", "checkout", "--", *touched], cwd=ROOT, check=False)
    for path in git_lines("ls-files", "--others", "--exclude-standard"):
        print(f"   untracked, not gitignored: {path}")
    print(f"tracked files modified after the guard: {len(git_lines('diff', '--name-only'))}")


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
