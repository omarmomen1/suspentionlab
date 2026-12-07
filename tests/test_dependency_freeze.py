"""The dependency freeze CI and the image install is complete, hashed and honest.

The defect this guards: CI resolved its own versions instead of installing a
pinned set, so a green suite pinned nothing - numpy 2.4.6 against a lock that
said 2.2.6, pandas 3.1.2 against 2.3.3, and numba and llvmlite, the two
packages the solver JITs on, absent from the lock altogether. These tests fail
if that comes back.
"""
from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROD = ROOT / "requirements-lock.txt"
DEV = ROOT / "requirements-lock-dev.txt"

# The packages whose version decides a solver number. A change here is a
# physics change, so it must be a deliberate edit to the freeze, never drift.
SOLVER_CRITICAL = ("numpy", "scipy", "numba", "llvmlite", "pandas", "sqlalchemy", "pydantic")


def _entries(path: Path) -> dict[str, tuple[str, list[str]]]:
    """name -> (version, hashes) for every pinned requirement in the file."""
    entries: dict[str, tuple[str, list[str]]] = {}
    name = None
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" in line and not line.startswith("--hash"):
            spec, _, hashes = line.partition(" \\")
            pkg, version = spec.split("==", 1)
            name = re.sub(r"[-_.]+", "-", pkg).lower()
            entries[name] = (version, [])
            for found in re.findall(r"--hash=sha256:([0-9a-f]{64})", hashes):
                entries[name][1].append(found)
        elif line.startswith("--hash") and name:
            entries[name][1].extend(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return entries


@pytest.mark.parametrize("path", [PROD, DEV], ids=["prod", "dev"])
def test_freeze_is_complete_and_hashed(path: Path) -> None:
    assert path.exists(), f"{path.name} is missing"
    entries = _entries(path)
    assert len(entries) > 50, f"{path.name} pins only {len(entries)} packages"
    unhashed = sorted(name for name, (_, hashes) in entries.items() if not hashes)
    assert not unhashed, f"{path.name}: no hashes for {unhashed}"
    for name in SOLVER_CRITICAL:
        assert name in entries, f"{path.name} does not pin {name}, which the solver runs on"


def test_dev_freeze_is_the_prod_freeze_plus_dev_tools() -> None:
    prod, dev = _entries(PROD), _entries(DEV)
    missing = sorted(set(prod) - set(dev))
    assert not missing, f"prod packages absent from the dev freeze: {missing}"
    mismatched = {
        name: (version, dev[name][0])
        for name, (version, _) in prod.items()
        if dev[name][0] != version
    }
    assert not mismatched, f"the two freezes disagree: {mismatched}"
    assert set(dev) > set(prod), "the dev freeze should carry packages the prod freeze does not"


def test_installed_solver_packages_match_the_freeze() -> None:
    dev = _entries(DEV)
    drift = []
    for name in SOLVER_CRITICAL:
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            pytest.skip(f"{name} is not installed in this environment")
        if installed != dev[name][0]:
            drift.append(f"{name}: installed {installed}, frozen {dev[name][0]}")
    assert not drift, "installed versions differ from the freeze: " + "; ".join(drift)


def test_ci_and_the_image_install_the_freeze() -> None:
    """The files only mean something if something installs them."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pip install --require-hashes -r requirements-lock-dev.txt" in ci
    assert 'pip install -e ".[dev,prod]"' not in ci, "CI is resolving its own versions again"
    for dockerfile in ("Dockerfile", "Dockerfile.backend"):
        text = (ROOT / dockerfile).read_text(encoding="utf-8")
        assert "uv pip install --require-hashes -r requirements-lock.txt" in text, dockerfile
        assert 'uv pip install -e ".[prod]"' not in text, f"{dockerfile} resolves its own versions"
