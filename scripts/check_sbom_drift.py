#!/usr/bin/env python3
"""SL-13: fail when the SBOM no longer describes the declared dependencies."""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def declared() -> set[str]:
    names: set[str] = set()
    for filename in ("requirements.txt", "requirements-backend.txt"):
        path = ROOT / filename
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = re.match(r"^([A-Za-z0-9_.\-]+)", line)
            if match:
                names.add(match.group(1).lower().replace("_", "-"))
    return names


def sbom_components() -> set[str]:
    sbom = json.loads((ROOT / "cyclonedx_sbom.json").read_text(encoding="utf-8"))
    names = set()
    for component in sbom.get("components", []):
        name = str(component.get("name", "")).lower().replace("_", "-")
        if name:
            names.add(name.split("==")[0])
    return names


def main() -> int:
    required = declared()
    present = sbom_components()
    missing = sorted(name for name in required if name not in present)
    if missing:
        print("SBOM drift: declared but not in cyclonedx_sbom.json:", ", ".join(missing))
        print("Regenerate the SBOM (cyclonedx-py) and commit it.")
        return 1
    print(f"SBOM covers all {len(required)} declared dependencies")
    return 0


if __name__ == "__main__":
    sys.exit(main())
