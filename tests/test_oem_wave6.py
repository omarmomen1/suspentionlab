"""Wave 6 re-audit findings: regressions found by re-reading the code, not the notes."""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def test_no_native_alert_dialogs_left_in_the_ui():
    """SL-07 / P1-UX-02: failures must surface in the themed modal, never a native alert."""
    offenders = []
    for pattern in ("app/**/*.tsx", "components/**/*.tsx", "hooks/**/*.ts"):
        for path in FRONTEND.glob(pattern):
            if path.name == "ModalHost.tsx":
                continue
            text = path.read_text(encoding="utf-8")
            for line in text.splitlines():
                if re.search(r"(?<![\w.])alert\(", line) and "alertModal(" not in line and 'role="alert"' not in line:
                    offenders.append(f"{path.relative_to(ROOT)}: {line.strip()[:80]}")
    assert offenders == [], "native alert() calls remain:\n" + "\n".join(offenders)


def test_frontend_solver_labels_match_the_registry():
    """SL-20 drift guard: a hardcoded solver name must exist in the registry."""
    from suspensionlab.physics.solver_contract import SOLVER_CONTRACTS

    known = set()
    for contract in SOLVER_CONTRACTS.values():
        known.add(contract.primary_solver)
        if contract.fallback_solver:
            known.add(contract.fallback_solver)

    # physics/solvers.py also accepts the SciPy methods the interop workspace
    # offers for cross-checking; those names are legal in the UI too.
    from suspensionlab.physics import solvers as solver_module

    source = pathlib.Path(solver_module.__file__).read_text(encoding="utf-8")
    match = re.search(r"valid_methods\s*=\s*\(([^)]*)\)", source)
    if match:
        known.update(re.findall(r'"([A-Za-z0-9]+)"', match.group(1)))

    unknown = set()
    for path in list(FRONTEND.glob("app/**/*.tsx")) + list(FRONTEND.glob("components/**/*.tsx")):
        text = path.read_text(encoding="utf-8")
        for token in re.findall(r"\b(RK45|BDF|Radau|LSODA|DOP853|Euler)\b", text):
            if token not in known:
                unknown.add(f"{token} in {path.relative_to(ROOT)}")
    assert unknown == set(), f"solver names the registry does not declare: {sorted(unknown)}"


def test_artifact_dependency_is_documented():
    """A clean clone cannot pass the phase3g/3h/3l suites; that must be written down."""
    doc = (ROOT / "tests" / "ARTIFACTS.md").read_text(encoding="utf-8")
    assert "data/" in doc and "gitignored" in doc
    assert "phase3h_final_validity_manifest.json" in doc
    assert "master" in doc, "the doc must say the failure predates this branch"
