"""A refusal raised one call away from the route must still reach the caller.

Two rules live here, in prose, in the place that enforces them.

1. A callable handed to a wrapper must be added to INVOKES_CALLABLE_ARGUMENT in the same PR.
   The scan below decides whether a handler can refuse by resolving the functions it calls.
   When a handler hands its work to a wrapper instead - `run_with_timeout(family, some_call())`
   - the refusal can come out of the wrapper, not out of the name at the call site, so the
   wrapper is registered here and the rule is applied to it. A new wrapper that is not
   registered is a hole the scan cannot see, which is why adding one is part of the PR that
   introduces it.

2. A catch-all is judged by resolving the receiver through the module's imports, not by
   matching a name. `ExperimentService.compare_setups` and
   `EngineeringDecisionLoopService.compare_setups` are different functions that share a name;
   one may raise an HTTPException and the other may not, and a name index cannot tell them
   apart. The resolution below follows `from X import y` to y's defining module and
   `X.method(...)` to class X's method, so the answer is about the code the route actually
   calls.

The shape this covers is the one that costs money: `TrialService.assert_trial_access` raises
the 403 and the quota limit, and it is called from a route, not written in one. A scan that
only reads route modules is blind to it.
"""
from __future__ import annotations

import ast
import subprocess
import sys
import textwrap
from pathlib import Path

PACKAGE = "suspensionlab"
PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src" / PACKAGE
ROUTES = PACKAGE_ROOT / "backend" / "api" / "routes"

# Wrappers that invoke a callable argument, so the refusal can come out of the wrapper rather
# than out of the name at the call site. Adding a wrapper here is part of the PR that adds it.
INVOKES_CALLABLE_ARGUMENT: frozenset[str] = frozenset({"run_with_timeout"})


def _is_http_exception(node: ast.expr | None) -> bool:
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Name):
        return node.id == "HTTPException"
    if isinstance(node, ast.Attribute):
        return node.attr == "HTTPException"
    return False


def _raises_http(fn: ast.AST) -> bool:
    return any(isinstance(n, ast.Raise) and _is_http_exception(n.exc) for n in ast.walk(fn))


def _is_catch_all(handler: ast.ExceptHandler) -> bool:
    t = handler.type
    if t is None:
        return True
    if isinstance(t, ast.Name):
        return t.id in ("Exception", "BaseException")
    if isinstance(t, ast.Attribute):
        return t.attr in ("Exception", "BaseException")
    if isinstance(t, ast.Tuple):
        return any(_is_catch_all(ast.ExceptHandler(type=e)) for e in t.elts)
    return False


def _guarded(handlers: list[ast.ExceptHandler], index: int) -> bool:
    for handler in handlers[:index]:
        t = handler.type
        if isinstance(t, ast.Name) and t.id == "HTTPException":
            return True
        if isinstance(t, ast.Attribute) and t.attr == "HTTPException":
            return True
    return False


def _module_name(package_root: Path, path: Path, package: str) -> str:
    rel = path.relative_to(package_root)
    parts = list(rel.parts)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = parts[-1][:-3]
    return ".".join([package] + parts)


def _definitions(package_root: Path, package: str):
    """module -> functions that raise, and module -> class -> methods that raise."""
    functions: dict[str, dict[str, bool]] = {}
    methods: dict[str, dict[str, dict[str, bool]]] = {}
    for path in package_root.rglob("*.py"):
        module = _module_name(package_root, path, package)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        functions[module] = {
            node.name: _raises_http(node)
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        methods[module] = {
            node.name: {
                child.name: _raises_http(child)
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            for node in tree.body
            if isinstance(node, ast.ClassDef)
        }
    return functions, methods


def _resolve_imports(tree: ast.AST, package_root: Path, package: str, methods) -> dict[str, tuple[str, str]]:
    """name in this module -> ("func" | "class", defining module)."""
    by_module = {
        _module_name(package_root, p, package): p
        for p in package_root.rglob("*.py")
    }
    resolved: dict[str, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.module is None or node.level:
            continue
        module = node.module
        if module not in by_module and module.split(".")[0] == package:
            continue
        for alias in node.names:
            if alias.name == "*":
                continue
            local = alias.asname or alias.name
            if alias.name in methods.get(module, {}):
                resolved[local] = ("class", module)
            else:
                resolved[local] = ("func", module)
    return resolved


def _violations(routes: Path, package_root: Path, package: str) -> list[str]:
    functions, methods = _definitions(package_root, package)
    found: list[str] = []
    for path in sorted(routes.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = _resolve_imports(tree, package_root, package, methods)
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(fn):
                if not isinstance(node, ast.Try):
                    continue
                for index, handler in enumerate(node.handlers):
                    if not _is_catch_all(handler) or _guarded(node.handlers, index):
                        continue
                    reasons: set[str] = set()
                    body = ast.Module(body=node.body, type_ignores=[])
                    for call in ast.walk(body):
                        if not isinstance(call, ast.Call):
                            continue
                        func = call.func
                        if isinstance(func, ast.Name) and func.id in imports:
                            kind, module = imports[func.id]
                            if kind == "func" and functions.get(module, {}).get(func.id):
                                reasons.add(f"{func.id} can raise in {module}")
                            if func.id in INVOKES_CALLABLE_ARGUMENT:
                                reasons.add(f"{func.id} invokes a callable argument")
                        elif (
                            isinstance(func, ast.Attribute)
                            and isinstance(func.value, ast.Name)
                            and func.value.id in imports
                        ):
                            kind, module = imports[func.value.id]
                            if kind == "class" and methods.get(module, {}).get(
                                func.value.id, {}
                            ).get(func.attr):
                                reasons.add(f"{func.value.id}.{func.attr} can raise in {module}")
                    if reasons:
                        where = path.relative_to(routes)
                        found.append(f"{where}::{fn.name}:{node.lineno} <- {'; '.join(sorted(reasons))}")
    return found


def test_no_unguarded_catch_all_swallows_a_refusal_raised_one_call_away() -> None:
    offenders = _violations(ROUTES, PACKAGE_ROOT, PACKAGE)
    assert not offenders, (
        "These handlers call something that refuses, and a catch-all would replace the refusal "
        "with a 500. Add `except HTTPException: raise` before the catch-all:\n  "
        + "\n  ".join(offenders)
    )


def _write(root: Path, relative: str, source: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source), encoding="utf-8")


def _synthetic(tmp_path: Path) -> tuple[Path, Path]:
    package_root = tmp_path / "pkg"
    routes = package_root / "backend" / "api" / "routes"
    _write(
        package_root,
        "services/svc.py",
        """
        from fastapi import HTTPException

        def refuse():
            raise HTTPException(status_code=403, detail="no")

        class Calm:
            def run(self):
                return 1
        """,
    )
    _write(
        package_root,
        "services/other.py",
        """
        from fastapi import HTTPException

        def run():
            raise HTTPException(status_code=402, detail="no")
        """,
    )
    return package_root, routes


def test_the_rule_reports_a_removed_guard_and_nothing_else(tmp_path: Path) -> None:
    package_root, routes = _synthetic(tmp_path)
    _write(
        routes,
        "r.py",
        """
        from fastapi import HTTPException
        from pkg.services.svc import refuse

        def handler():
            try:
                return refuse()
            except Exception:
                raise HTTPException(status_code=500, detail="failed")
        """,
    )
    offenders = _violations(routes, package_root, "pkg")
    assert len(offenders) == 1, offenders
    assert "r.py::handler" in offenders[0]
    assert "refuse" in offenders[0]


def test_a_guarded_handler_is_not_reported(tmp_path: Path) -> None:
    package_root, routes = _synthetic(tmp_path)
    _write(
        routes,
        "r.py",
        """
        from fastapi import HTTPException
        from pkg.services.svc import refuse

        def handler():
            try:
                return refuse()
            except HTTPException:
                raise
            except Exception:
                raise HTTPException(status_code=500, detail="failed")
        """,
    )
    assert _violations(routes, package_root, "pkg") == []


def test_a_shared_name_is_not_an_offence_when_the_receiver_cannot_raise(tmp_path: Path) -> None:
    """The four false positives, pinned as a rule rather than as a list.

    `pkg.services.other.run` raises, and `pkg.services.svc.Calm.run` does not. A handler that
    calls `Calm().run()` must not be reported just because something somewhere is called `run`,
    which is exactly how `compare_setups`, `create_session` and `calibrate_twin` were reported
    before the receiver was resolved.
    """
    package_root, routes = _synthetic(tmp_path)
    _write(
        routes,
        "r.py",
        """
        from fastapi import HTTPException
        from pkg.services.svc import Calm

        def handler():
            try:
                return Calm().run()
            except Exception:
                raise HTTPException(status_code=500, detail="failed")
        """,
    )
    assert _violations(routes, package_root, "pkg") == []


def test_every_registered_wrapper_actually_takes_a_callable() -> None:
    """A wrapper in INVOKES_CALLABLE_ARGUMENT must call one of its own parameters.

    Otherwise the registry becomes a place to silence the rule: a name added there stops the
    scan from looking at what the handler really calls.
    """
    source = (PACKAGE_ROOT / "backend" / "core" / "compute_timeout.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for name in INVOKES_CALLABLE_ARGUMENT:
        fns = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
        ]
        assert fns, f"{name} is registered as a wrapper but is not defined in backend/core/compute_timeout.py"
        params = {a.arg for a in fns[0].args.args} | {a.arg for a in fns[0].args.kwonlyargs}
        handed_to_a_call = {
            arg.id
            for call in ast.walk(fns[0])
            if isinstance(call, ast.Call)
            for arg in list(call.args) + [k.value for k in call.keywords]
            if isinstance(arg, ast.Name)
        }
        assert params & handed_to_a_call, (
            f"{name} is registered as a wrapper but never hands one of its own parameters to a "
            f"call: {sorted(params)}"
        )

ENTITLEMENT_TESTS = Path(__file__).resolve().parent / "test_route_refusals_reach_the_caller.py"

# The three tests that pin the money path by hand, in #393's file. This file points at them
# rather than copying them, so the pointer is enforced here: if they are deleted or renamed
# after #393 lands, this test goes red and the pointer cannot rot quietly.
ENTITLEMENT_NODEIDS = [
    "test_creating_a_question_reports_the_trial_limit_rather_than_a_failure",
    "test_investigating_an_event_reports_the_trial_limit_rather_than_a_failure",
    "test_investigating_a_residual_reports_the_trial_limit_rather_than_a_failure",
]


def test_the_hand_named_entitlement_tests_exist_and_are_collected() -> None:
    assert ENTITLEMENT_TESTS.exists(), (
        f"{ENTITLEMENT_TESTS.name} is gone. It holds the three tests that name the entitlement "
        "handlers by hand; this file's rule is the durable half and cannot replace them."
    )
    collected = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", str(ENTITLEMENT_TESTS)],
        capture_output=True,
        text=True,
        cwd=ENTITLEMENT_TESTS.parents[1],
    )
    assert collected.returncode == 0, collected.stdout + collected.stderr
    for name in ENTITLEMENT_NODEIDS:
        assert f"::{name}" in collected.stdout, (
            f"{name} is no longer collected from {ENTITLEMENT_TESTS.name}. Either restore it or "
            "update ENTITLEMENT_NODEIDS with the reason, because the money path is pinned there."
        )
