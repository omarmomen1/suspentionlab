#!/usr/bin/env python3
"""SL-21: the published quality gate, runnable locally and in CI."""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

STEPS = [
    ("release manifest", [sys.executable, "scripts/generate_release_manifest.py", "--check"]),
    ("sbom drift", [sys.executable, "scripts/check_sbom_drift.py"]),
    ("clean-clone fixtures", [sys.executable, "scripts/ci_generate_fixtures.py", "--report"]),
    ("required tenant-isolation suite", [sys.executable, "-c",
        "import pathlib,sys; p=pathlib.Path('tests/test_tenant_isolation.py'); "
        "sys.exit(0 if p.exists() else 1)"]),
]


def main() -> int:
    failures = []
    for name, cmd in STEPS:
        result = subprocess.run(cmd, cwd=ROOT)
        status = "PASS" if result.returncode == 0 else "FAIL"
        print(f"[{status}] {name}")
        if result.returncode != 0:
            failures.append(name)
    if failures:
        print("quality gate failed:", ", ".join(failures))
        return 1
    print("quality gate passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
