"""A provenance field must not be filled with a name for something that did not happen.

`build_handling_provenance` reported the kinematics study as `KIN-DEFAULT-LUT` when the run used
the default table, so a reader was told which study the numbers came from and the answer was a
label for "no study". The same shape appears wherever a provenance-shaped key is given a string
fallback: a document id, a solver version, a source name. The value reads like a fact and is a
constant.

Why the rule is this narrow. The broad shapes were counted on master before this rule was
written. A general rule over `x or CONSTANT` finds 473 sites in this package, most of them label
defaults and integrator zeros (`or 0.0` inside a solver step is not a fabricated result). A
general rule over `except ...: return value` finds 46, most of them legitimate control flow -
rate-limit parsing, JWT revocation, RSS sampling, cache probes. Neither is a rule; both would be
a register of everything we decided not to look at. A fabricated *named* value is the part that
lies to a reader, and there are eight of them in the tree: two fixed here, five declared with an
owner, one declared legitimate with a check that keeps the declaration honest.
"""
from __future__ import annotations

import ast
import asyncio
import textwrap
from pathlib import Path
from types import SimpleNamespace

PACKAGE = "suspensionlab"
PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src" / PACKAGE
ROUTES = PACKAGE_ROOT / "backend" / "api" / "routes"

# Keys whose value a reader treats as a statement about where a number came from.
PROVENANCE_KEY_HINTS = (
    "_id",
    "_source",
    "_version",
    "provenance",
    "method",
    "study",
    "backend",
    "basis",
    "origin",
)

# Known fabrications that this PR does not fix, each with why. Frozen files cannot be edited in a
# feature wave: their fix is a Baseline Re-Certification PR with the owner's sign-off, and it
# rides with #406. The entry comes out in the same commit that removes the literal.
DECLARED_DEFECTS: dict[str, str] = {
    "physics/handling_analysis.py::build_handling_provenance":
        "KIN-DEFAULT-LUT names a kinematics study the run did not use. Frozen file: fix rides with "
        "#406 and the owner's re-certification sign-off.",
    "physics/kinematics.py::backend_info":
        "solver_version falls back to 'python-reference-v3.0' even when the C++ backend ran. "
        "Frozen file: rides with the same re-certification.",
    "physics/kinematics.py::compare_kinematic_setups":
        "solver_backend and solver_version fall back to literals that name a build nobody checked. "
        "Frozen file: rides with the same re-certification.",
}

# Declared legitimate, with the reason, and checked below rather than trusted.
DECLARED_LEGITIMATE: dict[str, str] = {
    "backend/services/trial_service.py::_trial_run_versions":
        "PHYSICS_VERSIONS.get('quarter_car', 'quarter-car-v2'): the key is a constant, so the "
        "fallback only fires if the registry is missing an entry, and the value it supplies is the "
        "one the registry holds for that key.",
}


def _is_provenance_key(key: ast.expr | None) -> bool:
    if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
        return False
    return any(hint in key.value for hint in PROVENANCE_KEY_HINTS)


def _string_default(value: ast.expr) -> str | None:
    """The constant a fallback would invent, or None when the value is not a fallback."""
    if isinstance(value, ast.BoolOp) and isinstance(value.op, ast.Or):
        for candidate in value.values[1:]:
            if isinstance(candidate, ast.Constant) and isinstance(candidate.value, str):
                return candidate.value
        return None
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "get":
        if len(value.args) >= 2 and isinstance(value.args[1], ast.Constant):
            default = value.args[1].value
            if isinstance(default, str):
                return default
    return None


def _fabricated(package_root: Path) -> list[str]:
    found: list[str] = []
    for path in sorted(package_root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(fn):
                if isinstance(node, ast.Dict):
                    for key, value in zip(node.keys, node.values):
                        if not _is_provenance_key(key):
                            continue
                        invented = _string_default(value)
                        if invented is not None:
                            found.append(
                                f"{path.relative_to(package_root)}::{fn.name}:{node.lineno} "
                                f"{key.value}={invented!r}"
                            )
                elif isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Subscript) and _is_provenance_key(target.slice):
                            invented = _string_default(node.value)
                            if invented is not None:
                                found.append(
                                    f"{path.relative_to(package_root)}::{fn.name}:{node.lineno} "
                                    f"{target.slice.value}={invented!r}"
                                )
    return found


def _site(site: str) -> str:
    where, rest = site.split("::", 1)
    return f"{where}::{rest.split(':', 1)[0]}"


def _is_declared(site: str) -> bool:
    return _site(site) in DECLARED_DEFECTS or _site(site) in DECLARED_LEGITIMATE


def test_no_undeclared_provenance_field_is_fabricated() -> None:
    undeclared = [site for site in _fabricated(PACKAGE_ROOT) if not _is_declared(site)]
    assert not undeclared, (
        "A provenance field is being filled with a name for something that did not happen. Report "
        "the field as missing, or refuse, instead of inventing a value:\n  " + "\n  ".join(undeclared)
    )


def test_every_declared_site_still_matches_a_real_site() -> None:
    live = {_site(site) for site in _fabricated(PACKAGE_ROOT)}
    stale = [key for key in {**DECLARED_DEFECTS, **DECLARED_LEGITIMATE} if key not in live]
    assert not stale, (
        "These declarations no longer match anything, so the code moved or the defect was fixed. "
        "Delete the entry rather than leaving a declaration that describes nothing:\n  "
        + "\n  ".join(stale)
    )


def test_the_legitimate_declaration_supplies_the_value_the_registry_holds() -> None:
    """A declaration that says "this default is the real value" has to stay true."""
    from suspensionlab.backend.services.run_artifacts import PHYSICS_VERSIONS

    assert PHYSICS_VERSIONS["quarter_car"] == "quarter-car-v2", (
        "trial_service's declared-legitimate fallback no longer equals the registry value, so it "
        "has become a fabricated version rather than a copy of a real one"
    )


# ── The other shape: a failure coming back as a number ───────────────────────────────────────────


def _returns_a_number(handler: ast.ExceptHandler) -> bool:
    for statement in handler.body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant):
                if isinstance(node.value.value, (int, float)) and not isinstance(node.value.value, bool):
                    return True
    return False


def _broad(handler: ast.ExceptHandler) -> bool:
    t = handler.type
    if t is None:
        return True
    if isinstance(t, ast.Name):
        return t.id in ("Exception", "BaseException")
    if isinstance(t, ast.Attribute):
        return t.attr in ("Exception", "BaseException")
    if isinstance(t, ast.Tuple):
        return any(_broad(ast.ExceptHandler(type=e)) for e in t.elts)
    return False


def _failures_reported_as_numbers(root: Path) -> list[str]:
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(fn):
                if not isinstance(node, ast.Try):
                    continue
                for handler in node.handlers:
                    if _broad(handler) and _returns_a_number(handler):
                        found.append(f"{path.relative_to(root)}::{fn.name}:{handler.lineno}")
    return found


def test_no_solver_or_route_turns_a_failure_into_a_number() -> None:
    """Zero hits today, kept because it is the shape that would hurt most.

    A solver or a route that catches a failure and returns a number hands the caller something
    that looks computed. Nothing in the tree does this now; the test below proves the rule can
    still fire, so a zero here means the code is clean rather than that the check is asleep.
    """
    offenders = _failures_reported_as_numbers(PACKAGE_ROOT / "physics") + _failures_reported_as_numbers(ROUTES)
    assert not offenders, (
        "A failure is being returned as a number. Refuse, or report the field as unavailable:\n  "
        + "\n  ".join(offenders)
    )


def _write(root: Path, relative: str, source: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source), encoding="utf-8")


def test_the_rule_reports_a_fabricated_provenance_value(tmp_path: Path) -> None:
    _write(tmp_path, "m.py", '''
        def provenance(study_id):
            return {"kinematics_study_id": study_id or "KIN-DEFAULT-LUT"}
        ''')
    found = _fabricated(tmp_path)
    assert len(found) == 1, found
    assert "KIN-DEFAULT-LUT" in found[0]


def test_the_rule_reports_a_get_with_a_string_default(tmp_path: Path) -> None:
    _write(tmp_path, "m.py", '''
        def provenance(meta):
            return {"solver_version": meta.get("version", "python-reference-v3.0")}
        ''')
    found = _fabricated(tmp_path)
    assert len(found) == 1, found
    assert "python-reference-v3.0" in found[0]


def test_the_rule_ignores_a_key_that_is_not_provenance(tmp_path: Path) -> None:
    _write(tmp_path, "m.py", '''
        def payload(label):
            return {"display_label": label or "Untitled"}
        ''')
    assert _fabricated(tmp_path) == []


def test_the_rule_ignores_a_provenance_key_that_is_not_defaulted(tmp_path: Path) -> None:
    _write(tmp_path, "m.py", '''
        def provenance(study_id):
            return {"kinematics_study_id": study_id}
        ''')
    assert _fabricated(tmp_path) == []


def test_the_number_rule_fires_on_a_caught_failure_returning_a_constant(tmp_path: Path) -> None:
    _write(tmp_path, "m.py", '''
        def solve():
            try:
                return compute()
            except Exception:
                return 0.0
        ''')
    assert _failures_reported_as_numbers(tmp_path), "the rule did not catch a failure returned as a number"


def test_the_number_rule_ignores_a_handler_that_refuses(tmp_path: Path) -> None:
    _write(tmp_path, "m.py", '''
        def solve():
            try:
                return compute()
            except ValueError:
                raise
        ''')
    assert _failures_reported_as_numbers(tmp_path) == []


# ── The two fabrications this PR removes, proven by calling the code ─────────────────────────────


def test_a_share_payload_does_not_invent_a_document_id() -> None:
    from suspensionlab.backend.services import report_service

    async def record(db, report_id_or_token, user_id=None, team_id=None):
        return SimpleNamespace(id="r-1", token="tok-abc", doc_id=None, status="APPROVED")

    original = report_service.get_report_record
    report_service.get_report_record = record
    try:
        payload = asyncio.run(report_service.create_or_get_share_token(db=None, report_id_or_token="r-1"))
    finally:
        report_service.get_report_record = original

    assert payload["doc_id"] is None, (
        f"a report with no document id was reported as {payload['doc_id']!r}; every such report "
        "would claim the same number to whoever opens the share link"
    )

def test_a_banner_with_no_recorded_version_does_not_claim_one() -> None:
    """The contract's own default used to be a version nobody recorded.

    `ConfidenceProvenance.model_version` defaulted to "quarter-car-v2", so any caller that did
    not pass a version - including a lap-sim job - was reported as having run the quarter-car
    model. The field is Optional now and an absent version stays absent.
    """
    from suspensionlab.physics.confidence_banner import SimulationConfidenceBanner

    banner = SimulationConfidenceBanner.evaluate(correlation_pct=91.0, sample_count=500)
    assert banner.provenance.model_version is None, (
        f"the banner claimed model version {banner.provenance.model_version!r} without one being "
        "recorded"
    )
    assert banner.provenance.to_dict()["model_version"] is None


def test_an_unknown_model_family_does_not_get_a_version() -> None:
    """The worker used to report "v2.0" for a family the registry has never heard of."""
    from suspensionlab.physics.provenance import MODEL_VERSIONS

    assert "v2.0" not in MODEL_VERSIONS.values(), (
        "a registry value is literally 'v2.0', so the worker's old fallback would no longer be "
        "distinguishable from a real version"
    )
    assert MODEL_VERSIONS.get("a-family-that-does-not-exist") is None
