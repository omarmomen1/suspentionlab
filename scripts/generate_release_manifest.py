#!/usr/bin/env python3
"""SL-12: generate release_manifest.json from the repo, never by hand.

Truth sources: src/suspensionlab/__init__.py (version), git HEAD (commit),
pyproject.toml (python requirement), frontend/package.json (Next.js major).
Run with --check in CI to fail on drift.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "release_manifest.json"


def _version() -> str:
    text = (ROOT / "src" / "suspensionlab" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not match:
        raise SystemExit("no __version__ in src/suspensionlab/__init__.py")
    return match.group(1)


def _resolves(sha: str) -> bool:
    """True when this commit object exists in the repository."""
    if not sha:
        return False
    try:
        subprocess.check_output(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        return False


def _on_head(sha: str) -> bool:
    """True when this commit is in the history of HEAD, not merely in the object store.

    A sha can resolve and still name a build nobody can reach from the release: a branch
    tip that was never merged, for instance. A manifest is a claim about what was built, so
    it has to name a commit in the history a reader of this release actually has.
    """
    try:
        subprocess.check_output(
            ["git", "merge-base", "--is-ancestor", sha, "HEAD"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        return False


def _git_commit() -> str:
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "UNKNOWN"
    # Never record a commit this repository cannot resolve: UNKNOWN is honest, a sha that
    # nobody can look up is a plausible lie.
    return sha if _resolves(sha) else "UNKNOWN"


def _python_requires() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'requires-python\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else ">=3.11"


def _frontend_dep(name: str) -> str:
    pkg = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    return pkg["dependencies"][name]


def _next_version() -> str:
    return _frontend_dep("next")


def build() -> dict:
    version = _version()
    return {
        "name": "suspensionlab-pro",
        "version": version,
        "build_id": f"BUILD-REL-{version}",
        "git_commit": _git_commit(),
        "release_date": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "runtime": {
            "python_requires": _python_requires(),
            "next": _next_version(),
            "react": _frontend_dep("react"),
        },
        "generated_by": "scripts/generate_release_manifest.py",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail when the file on disk is stale")
    args = parser.parse_args()

    expected = build()
    if args.check:
        if not MANIFEST.exists():
            print("release_manifest.json missing")
            return 1
        current = json.loads(MANIFEST.read_text(encoding="utf-8"))
        # git_commit cannot equal HEAD inside the tree that defines it, so the
        # check validates that it is a real commit SHA rather than comparing it
        # to the commit the check runs on. Everything else must match exactly.
        drift = {
            key: (current.get(key), value)
            for key, value in expected.items()
            if key not in ("release_date", "git_commit") and current.get(key) != value
        }
        recorded = str(current.get("git_commit", ""))
        if not re.fullmatch(r"[0-9a-f]{40}", recorded):
            drift["git_commit"] = (recorded, "a 40-char commit SHA")
        elif not _resolves(recorded):
            # The guard that used to sit here accepted any 40 hex characters, so a sha from
            # a branch that was never merged passed while naming a build no reader could
            # look up. Resolvable, or the manifest is wrong.
            drift["git_commit"] = (recorded, "a commit that exists in this repository")
        elif not _on_head(recorded):
            drift["git_commit"] = (recorded, "a commit in the history of HEAD")
        if drift:
            print("release_manifest.json is stale:", json.dumps(drift, indent=2))
            return 1
        print(f"release_manifest.json matches version/runtime truth (built from {recorded[:12]})")
        return 0

    MANIFEST.write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST.relative_to(ROOT)} for {expected['version']} @ {expected['git_commit'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
