"""Read earlier-phase numbers from the artifacts those phases wrote.

An audit that compares against an earlier phase has to read that phase's
result. Typing the earlier number into the audit script instead turns a
measurement into a constant: the comparison then reports the difference
between the current run and a copy of whatever the earlier number was on the
day it was pasted in, and nothing fails when the two drift apart.

Every reader here returns ``NOT_AVAILABLE`` rather than a number when the
artifact it needs is missing, so a report says "not measured" instead of
inventing agreement.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any, Mapping, Optional

NOT_AVAILABLE = "NOT_AVAILABLE"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

# Written by scripts/run_phase3h1_audit.py, read by the Phase 3H.1 tests.
PHASE3H1_COUNTERFACTUALS = DATA_DIR / "phase3h1_counterfactuals.json"


def _load_counterfactuals(path: Optional[Path]) -> Mapping[str, Any]:
    p = Path(path) if path is not None else PHASE3H1_COUNTERFACTUALS
    if not p.exists():
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    cfs = payload.get("counterfactuals")
    return cfs if isinstance(cfs, Mapping) else {}


def phase3h1_counterfactual_metric(
    case_key: str,
    metric: str,
    counterfactuals: Optional[Mapping[str, Any]] = None,
) -> Any:
    """One metric from one Phase 3H.1 counterfactual, or NOT_AVAILABLE.

    ``case_key`` is the key the Phase 3H.1 script used, e.g.
    ``CF_B2_MeasTorque_PhysicalRatio``. Pass ``counterfactuals`` to reuse a
    single load across several reads.
    """
    cfs = counterfactuals if counterfactuals is not None else _load_counterfactuals(None)
    case = cfs.get(case_key)
    if not isinstance(case, Mapping):
        return NOT_AVAILABLE
    value = case.get(metric)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return NOT_AVAILABLE
    return value


def phase3h1_counterfactuals(path: Optional[Path] = None) -> Mapping[str, Any]:
    """The whole Phase 3H.1 counterfactual block, or an empty mapping."""
    return _load_counterfactuals(path)


def phase3h1_source_label(path: Optional[Path] = None) -> str:
    """Where a read came from, for the report to cite."""
    p = Path(path) if path is not None else PHASE3H1_COUNTERFACTUALS
    return str(p.relative_to(PROJECT_ROOT)) if p.is_relative_to(PROJECT_ROOT) else str(p)


# ---------------------------------------------------------------------------
# Guard: an audit script may not carry a remembered number as a literal.
# ---------------------------------------------------------------------------

RESULT_KEY_PATTERN = re.compile(
    r"(rmse|_error|error_|delta|residual|deviation|overshoot|sensitivity)", re.I
)
TOLERANCE_KEY_PATTERN = re.compile(
    r"(max|min|threshold|limit|tol|tolerance|pct|percent|percentage|window|duration|_kj$)",
    re.I,
)

# Constants that are structure rather than measurement: a halving, a percent
# conversion, a megajoule scaling. They show up inside ordinary arithmetic on
# result lines and are not remembered results.
STRUCTURAL_CONSTANTS = frozenset(
    {0, 1, 2, 3, 4, 10, 100, 1000, 1000000, 0.0, 1.0, 2.0, 0.5, 100.0, 1000.0, 1e-6, 1e6}
)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _embedded_constants(node: Any) -> list:
    """Numeric constants used as operands inside an expression.

    ``float(metric - 4.4821)`` is a comparison against a remembered number
    just as much as ``"rmse": 4.4821`` is, and neither the dict-value scan nor
    the ``NAME = number`` scan sees it.
    """
    found = []
    for sub in ast.walk(node):
        if not isinstance(sub, ast.BinOp):
            continue
        for operand in (sub.left, sub.right):
            if not (isinstance(operand, ast.Constant) and _is_number(operand.value)):
                continue
            if operand.value in STRUCTURAL_CONSTANTS:
                continue
            found.append((operand.value, operand.lineno))
    return found


def _is_result_name(name: str) -> bool:
    return bool(RESULT_KEY_PATTERN.search(name)) and not TOLERANCE_KEY_PATTERN.search(name)


def scan_scripts(scripts_dir: Optional[Path] = None):
    """(hits, unparsed) over ``scripts/*.py``.

    ``unparsed`` names the files that could not be read as Python, so the guard
    cannot be bypassed by making a script unparseable: the test pins the known
    set.
    """
    root = Path(scripts_dir) if scripts_dir is not None else PROJECT_ROOT / "scripts"
    found = []
    unparsed = []
    for path in sorted(root.glob("*.py")):
        try:
            label = str(path.resolve().relative_to(PROJECT_ROOT))
        except ValueError:
            label = str(path)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            unparsed.append(label)
            continue

        def add(key: str, value: Any, line: int, shape: str, _label: str = label) -> None:
            found.append(
                {"file": _label, "key": key, "value": value, "line": line, "shape": shape}
            )

        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                        continue
                    if not _is_result_name(k.value):
                        continue
                    if isinstance(v, ast.Constant) and _is_number(v.value):
                        add(k.value, v.value, v.lineno, "dict")
                    else:
                        for value, line in _embedded_constants(v):
                            add(k.value, value, line, "expression")
            elif isinstance(node, ast.Assign):
                if isinstance(node.value, ast.Constant) and _is_number(node.value.value):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and _is_result_name(target.id):
                            add(target.id, node.value.value, node.value.lineno, "assign")
                    continue
                for target in node.targets:
                    if not (isinstance(target, ast.Name) and _is_result_name(target.id)):
                        continue
                    for value, line in _embedded_constants(node.value):
                        add(target.id, value, line, "expression")
    return sorted(found, key=lambda r: (r["file"], r["line"], r["key"])), unparsed


def scan_expected_value_literals(scripts_dir: Optional[Path] = None) -> list:
    """Numeric literals under result-shaped names anywhere in ``scripts/*.py``.

    Returns ``[{"file", "key", "value", "line", "shape"}, ...]`` sorted by file
    and line. ``shape`` is ``dict`` for a dict value, ``assign`` for a bare
    ``NAME = number``, and ``expression`` for a number embedded inside an
    expression, which is how a remembered baseline hides when it is not the
    whole value.

    Tolerance-shaped names (max, threshold, limit, ...) are exempt: a threshold
    is a decision, not a measurement.
    """
    hits, _unparsed = scan_scripts(scripts_dir)
    return hits
