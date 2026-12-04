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


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def scan_expected_value_literals(scripts_dir: Optional[Path] = None) -> list:
    """Numeric literals under result-shaped names in ``scripts/run_phase*.py``.

    Returns ``[{"file", "key", "value", "line"}, ...]`` sorted by file and line.
    Tolerance-shaped names (max, threshold, limit, ...) are exempt: a threshold
    is a decision, not a measurement.
    """
    root = Path(scripts_dir) if scripts_dir is not None else PROJECT_ROOT / "scripts"
    found = []
    for path in sorted(root.glob("run_phase*.py")):
        try:
            label = str(path.resolve().relative_to(PROJECT_ROOT))
        except ValueError:
            label = str(path)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                        continue
                    if not (isinstance(v, ast.Constant) and _is_number(v.value)):
                        continue
                    if not RESULT_KEY_PATTERN.search(k.value):
                        continue
                    if TOLERANCE_KEY_PATTERN.search(k.value):
                        continue
                    found.append(
                        {"file": label, "key": k.value, "value": v.value, "line": v.lineno}
                    )
            elif isinstance(node, ast.Assign):
                if not (isinstance(node.value, ast.Constant) and _is_number(node.value.value)):
                    continue
                for target in node.targets:
                    if not isinstance(target, ast.Name):
                        continue
                    if not RESULT_KEY_PATTERN.search(target.id):
                        continue
                    if TOLERANCE_KEY_PATTERN.search(target.id):
                        continue
                    found.append(
                        {
                            "file": label,
                            "key": target.id,
                            "value": node.value.value,
                            "line": node.value.lineno,
                        }
                    )
    return sorted(found, key=lambda r: (r["file"], r["line"], r["key"]))
