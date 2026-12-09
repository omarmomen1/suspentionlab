#!/usr/bin/env python3
"""Partition the test suite into N CI shards, and prove the partition is complete.

The Python suite is one serial pytest process that takes about 46 minutes, and
about 44% of that is fourteen files of physics and lap-sim work. Splitting the
files across runners cuts the wall clock without changing what runs.

Two guarantees, both enforced rather than warned:

  * every ``tests/**/test_*.py`` file is assigned to exactly one shard;
  * no shard is empty.

``--check`` verifies them and exits non-zero if either fails, so a shard that
would run nothing, or a file that would run nowhere, fails the build instead of
looking green.

``--verify-union`` is the second half of the proof: it takes the nodeids pytest
collects from the whole ``tests/`` tree and the nodeids each shard collected, and
fails unless the union of the shards is exactly the whole set, once each. That is
what makes "the shards ran the suite" a measurement rather than an assumption.

The weights only affect balance. They never change which tests run: the
assignment is a partition of the file list, computed the same way every time.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

TESTS_DIR = Path("tests")

# Measured with `pytest --durations=25` in the serial job (3274 passed, 534
# skipped, 2773.38s): the slowest 25 tests sum to about 1120s and come from these
# files. Seconds are the file's share of that block, rounded up.
MEASURED_SECONDS = {
    "tests/test_lap_sim_ggv_closed_loop.py": 610,
    "tests/test_forward_calibration_and_uncertainty.py": 140,
    "tests/test_physics_error_register.py": 70,
    "tests/test_post_track_loop_and_twin.py": 75,
    "tests/test_v2_phase3_physics.py": 40,
    "tests/test_real_vehicle_dynamics_and_lap_sim.py": 40,
    "tests/test_forensic_remediation_p0.py": 65,
    "tests/test_actual_trace_optimize_to_post_track.py": 36,
    "tests/test_14dof_telemetry_channels.py": 65,
    "tests/test_dynamic_lap_acceptance.py": 32,
    "tests/test_parameter_identification_digital_twin.py": 31,
    "tests/test_parameter_identification_hostile.py": 31,
    "tests/test_independent_scientific_validation.py": 30,
    "tests/apexsim/test_router_api.py": 28,
}

# The remaining files average (2773 - 1220) / 491 ~= 3.2s each.
DEFAULT_SECONDS = 3.2


def test_files() -> list[Path]:
    files = sorted(p for p in TESTS_DIR.rglob("test_*.py") if p.is_file())
    if not files:
        raise SystemExit(f"no test files found under {TESTS_DIR}/ - refusing to plan an empty suite")
    return files


def weight(path: Path) -> float:
    return float(MEASURED_SECONDS.get(path.as_posix(), DEFAULT_SECONDS))


def partition(shards: int) -> list[list[Path]]:
    """Longest-first greedy packing: deterministic, and within a few percent of optimal."""
    if shards < 1:
        raise SystemExit("--shards must be at least 1")
    files = test_files()
    order = sorted(files, key=lambda p: (-weight(p), p.as_posix()))
    buckets: list[list[Path]] = [[] for _ in range(shards)]
    loads = [0.0] * shards
    for path in order:
        target = min(range(shards), key=lambda i: (loads[i], i))
        buckets[target].append(path)
        loads[target] += weight(path)
    for bucket in buckets:
        bucket.sort(key=lambda p: p.as_posix())
    return buckets


def cmd_check(shards: int) -> int:
    buckets = partition(shards)
    files = test_files()
    problems: list[str] = []

    assigned: list[str] = []
    for i, bucket in enumerate(buckets, start=1):
        if not bucket:
            problems.append(f"shard {i} is empty")
        assigned.extend(p.as_posix() for p in bucket)

    seen: dict[str, int] = {}
    for name in assigned:
        seen[name] = seen.get(name, 0) + 1
    duplicated = sorted(n for n, c in seen.items() if c > 1)
    missing = sorted({p.as_posix() for p in files} - set(assigned))
    unknown = sorted(set(assigned) - {p.as_posix() for p in files})

    if duplicated:
        problems.append(f"{len(duplicated)} file(s) assigned more than once, e.g. {duplicated[:3]}")
    if missing:
        problems.append(f"{len(missing)} file(s) assigned nowhere, e.g. {missing[:3]}")
    if unknown:
        problems.append(f"{len(unknown)} assigned file(s) do not exist, e.g. {unknown[:3]}")

    total_seconds = sum(weight(p) for p in files)
    print(f"shard plan: {len(files)} test files across {shards} shard(s)")
    for i, bucket in enumerate(buckets, start=1):
        secs = sum(weight(p) for p in bucket)
        share = 100.0 * secs / total_seconds if total_seconds else 0.0
        print(f"  shard {i}: {len(bucket):3d} files, ~{secs / 60:5.1f} min ({share:4.1f}%)")

    if problems:
        print("SHARD PLAN IS INVALID:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("shard plan covers every test file exactly once")
    return 0


def cmd_print(shards: int, shard: int, newline: bool) -> int:
    buckets = partition(shards)
    if not 1 <= shard <= shards:
        print(f"--shard must be between 1 and {shards}", file=sys.stderr)
        return 1
    names = [p.as_posix() for p in buckets[shard - 1]]
    if not names:
        print(f"shard {shard} has no files - refusing to run an empty shard", file=sys.stderr)
        return 1
    print(("\n" if newline else " ").join(names))
    return 0


def _read_nodeids(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text().splitlines() if line.strip().startswith("tests/")]


def cmd_verify_union(all_path: str, shard_paths: list[str]) -> int:
    full = _read_nodeids(Path(all_path))
    if not full:
        print(f"{all_path} lists no nodeids - the collection step did not run", file=sys.stderr)
        return 1
    union: dict[str, int] = {}
    for name in shard_paths:
        ids = _read_nodeids(Path(name))
        print(f"  {name}: {len(ids)} nodeids")
        for nodeid in ids:
            union[nodeid] = union.get(nodeid, 0) + 1

    duplicated = sorted(n for n, c in union.items() if c > 1)
    missing = sorted(set(full) - set(union))
    extra = sorted(set(union) - set(full))

    print(f"collected by the whole tree: {len(full)}")
    print(f"collected across the shards: {len(union)} (unique {len(set(union))})")

    problems = []
    if duplicated:
        problems.append(f"{len(duplicated)} nodeid(s) collected by more than one shard, e.g. {duplicated[:3]}")
    if missing:
        problems.append(f"{len(missing)} nodeid(s) collected by no shard, e.g. {missing[:3]}")
    if extra:
        problems.append(f"{len(extra)} nodeid(s) collected by a shard but not by the tree, e.g. {extra[:3]}")
    if problems:
        print("SHARD UNION DOES NOT EQUAL THE SUITE:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("every nodeid the tree collects was collected by exactly one shard")
    return 0


def cmd_counts(paths: list[str]) -> int:
    """Sum the shard JUnit files and print the suite's totals.

    The partition is proven by nodeids, but a count line is what makes the run
    auditable after the fact: four shards that collected every nodeid but ran
    fewer of them than the serial suite would be visible here.
    """
    import xml.etree.ElementTree as ET

    tests = failures = errors = skipped = 0
    for name in sorted(paths):
        root = ET.parse(name).getroot()
        suites = [root] if root.tag == "testsuite" else list(root)
        for suite in suites:
            if suite.tag != "testsuite":
                continue
            tests += int(suite.get("tests", 0))
            failures += int(suite.get("failures", 0))
            errors += int(suite.get("errors", 0))
            skipped += int(suite.get("skipped", 0))
    passed = tests - failures - errors - skipped
    print(f"shards total: {tests} tests, {passed} passed, {skipped} skipped, {failures} failed, {errors} errors")
    if failures or errors:
        print("a shard recorded failures or errors", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shards", type=int, default=4, help="number of shards (default 4)")
    parser.add_argument("--shard", type=int, help="print the files for this shard (1-based)")
    parser.add_argument("--print-files", action="store_true", help="print the shard's test files")
    parser.add_argument("--newline", action="store_true", help="one file per line instead of space separated")
    parser.add_argument("--check", action="store_true", help="verify the partition covers every file exactly once")
    parser.add_argument("--verify-union", nargs="+", metavar="FILE", help="all-nodeids.txt then each shard's nodeids file")
    parser.add_argument("--counts", nargs="+", metavar="JUNIT", help="sum the shard JUnit files and print the totals")
    args = parser.parse_args()

    if args.counts:
        return cmd_counts(args.counts)
    if args.verify_union:
        if len(args.verify_union) < 2:
            parser.error("--verify-union needs the full nodeid list and at least one shard list")
        return cmd_verify_union(args.verify_union[0], args.verify_union[1:])
    if args.check:
        return cmd_check(args.shards)
    if args.print_files:
        if args.shard is None:
            parser.error("--print-files needs --shard")
        return cmd_print(args.shards, args.shard, args.newline)
    parser.error("nothing to do: pass --check, --print-files --shard N, or --verify-union")


if __name__ == "__main__":
    raise SystemExit(main())
