"""The calibration engine is unreachable, and this is what keeps the sign honest.

calibration/engine.py carries a warning saying nothing in src constructs it and nothing
outside the calibration package imports the package, and that it must not be wired up until
the validity design is settled. A docstring nobody checks rots, so this test pins the fact
the warning depends on. If the engine ever gains a caller, this fails and the warning has to
be re-argued rather than quietly outgrown.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
PACKAGE = SRC / "suspensionlab" / "calibration"
ENGINE = PACKAGE / "engine.py"


def _python_files(root: Path):
    return [p for p in root.rglob("*.py") if "__pycache__" not in p.parts]


def test_the_engine_still_exists_and_still_carries_the_warning():
    text = ENGINE.read_text()
    assert "UNREACHABLE AND NOT TO BE WIRED UP YET" in text


def test_nothing_in_src_constructs_the_engine():
    offenders = [
        f"{p.relative_to(SRC)}:{i}"
        for p in _python_files(SRC)
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1)
        if re.search(r"\bParameterIdentificationEngine\s*\(", line)
    ]
    assert offenders == [], f"the engine has a caller: {offenders}"


def test_nothing_outside_the_calibration_package_imports_this_engine():
    """The package's registry and observability modules are imported elsewhere and may be;
    this engine is not, and that is the clause the warning depends on."""
    offenders = []
    for p in _python_files(SRC):
        if PACKAGE in p.parents:
            continue
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            if re.search(r"^\s*(from|import)\s+suspensionlab\.calibration\.engine\b", line):
                offenders.append(f"{p.relative_to(SRC)}:{i}")
            elif re.search(r"\bParameterIdentificationEngine\b", line) and not line.strip().startswith("#"):
                offenders.append(f"{p.relative_to(SRC)}:{i}")
    assert offenders == [], f"the engine is imported outside the package: {offenders}"
