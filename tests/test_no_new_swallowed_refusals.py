"""A refusal must not be swallowed by a catch-all on its way to the caller.

`except Exception` catches `HTTPException` too. When a route raises a 403, a 422 or a
limit exception inside a `try` and a catch-all further out replaces it with a generic
500, the caller cannot tell an impossible input or an exhausted entitlement from a
broken solver. Seven routes shipped that way (fixed in #392 and #393).

This is the durable half: it fails when a route module grows a new one.

The fix it asks for is one line, ahead of the catch-all:

    except HTTPException:
        raise

Set BASELINE entries are the sites that already existed when this check landed and
have not been read yet; each is a lead, not an accepted design. Remove an entry when
the site is fixed. Never add one to make CI green.
"""
from __future__ import annotations

import ast
from pathlib import Path


ROUTES = Path(__file__).resolve().parents[1] / "src/suspensionlab/backend/api/routes"

# Sites present when this check landed, keyed file::function. Each is a lead, not an
# accepted design: it needs reading before it is touched, and several look like
# recursion or a name collision rather than a real swallow. Fixing a site means
# deleting its line here. Never add a line to make CI green.
BASELINE: set[str] = {
    "blind_session_routes.py::create_session",
    "experiment_routes.py::compare_setups",
    "solver_interop_routes.py::start_import_operation_endpoint",
    "solver_interop_routes.py::upload_import_file_endpoint",
    "twin_routes.py::calibrate_twin",
}

# Fixed since this check landed, and therefore no longer in BASELINE:
# #392 (merged, 17edc104) guards simulate/handling.py::get_handling_diagram,
# run_handling_scenario, compare_setups_endpoint and parameter_sweep_endpoint. Those
# four are no longer offenders, so their lines came out and the number went down with
# them.
#
# What this check cannot see: a handler that calls a service which raises the
# HTTPException for it. The entitlement refusals fixed in #393 are exactly that shape -
# the raise lives in TrialService.assert_trial_access, not in the route - so those sites
# never appeared here and are covered by tests that force the refusal instead
# (tests/test_route_refusals_reach_the_caller.py).

# The allowlist is pinned, like the artifact gate pins its set. This number may only go
# down. Adding a site means raising it in a reviewed diff, with a reason, which is the
# friction that stops this file becoming a register of everything we decided not to fix.
ALLOWLISTED_SITES = 5

FIX = "add `except HTTPException: raise` before this handler"


def _is_http_exception(node: ast.expr | None) -> bool:
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Name):
        return node.id == "HTTPException"
    if isinstance(node, ast.Attribute):
        return node.attr == "HTTPException"
    if isinstance(node, ast.Tuple):
        return any(_is_http_exception(e) for e in node.elts)
    return False


def _is_catch_all(handler: ast.ExceptHandler) -> bool:
    t = handler.type
    if t is None:
        return True
    if isinstance(t, ast.Tuple):
        return any(_is_catch_all(ast.ExceptHandler(type=e)) for e in t.elts)
    if isinstance(t, ast.Name):
        return t.id in ("Exception", "BaseException")
    if isinstance(t, ast.Attribute):
        return t.attr in ("Exception", "BaseException")
    return False


def _guarded(handlers: list[ast.ExceptHandler], index: int) -> bool:
    """True when a handler before `index` re-raises HTTPException, or the catch-all does."""
    for handler in handlers[: index + 1]:
        if not _is_http_exception(handler.type):
            continue
        for node in ast.walk(handler):
            if isinstance(node, ast.Raise):
                return True
    return False


def _names_raising_http_exception(tree: ast.Module) -> set[str]:
    """Functions and methods in this module that raise HTTPException, by name."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Raise) and _is_http_exception(inner.exc):
                    out.add(node.name)
                    break
    return out


def _calls(node: ast.AST) -> set[str]:
    out: set[str] = set()
    for inner in ast.walk(node):
        if isinstance(inner, ast.Call):
            f = inner.func
            if isinstance(f, ast.Name):
                out.add(f.id)
            elif isinstance(f, ast.Attribute):
                out.add(f.attr)
    return out


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    raisers = _names_raising_http_exception(tree)
    found: list[str] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(fn):
            if not isinstance(node, ast.Try):
                continue
            for index, handler in enumerate(node.handlers):
                if not _is_catch_all(handler) or _guarded(node.handlers, index):
                    continue
                body = ast.Module(body=node.body, type_ignores=[])
                reachable = any(
                    isinstance(n, ast.Raise) and _is_http_exception(n.exc) for n in ast.walk(body)
                ) or bool(_calls(body) & raisers)
                if reachable:
                    try:
                        where = path.relative_to(ROUTES)
                    except ValueError:
                        where = Path(path.name)
                    found.append(f"{where}::{fn.name}:{node.lineno}")
    return found


def test_the_allowlist_only_shrinks() -> None:
    assert len(BASELINE) == ALLOWLISTED_SITES, (
        f"the allowlist holds {len(BASELINE)} sites but ALLOWLISTED_SITES says {ALLOWLISTED_SITES}. "
        "Fixing a site means deleting its line and lowering the number in the same commit. "
        "Adding a site means raising it, with the reason in the diff."
    )


def test_no_new_catch_all_swallows_a_refusal() -> None:
    offenders = sorted(
        violation for path in ROUTES.rglob("*.py") for violation in _violations(path)
    )
    def key(site: str) -> str:
        where, rest = site.split("::", 1)
        return f"{where}::{rest.rsplit(':', 1)[0]}"

    new = [site for site in offenders if key(site) not in BASELINE]
    assert not new, (
        "A catch-all in a route handler can replace a refusal with a 500. For each site below, "
        + FIX
        + ":\n  "
        + "\n  ".join(new)
    )


def test_the_check_fires_on_a_swallow_and_passes_on_a_guard(tmp_path: Path) -> None:
    """The rule itself: a synthetic swallow must be caught, a guarded one must not."""
    swallow = tmp_path / "swallow.py"
    swallow.write_text(
        "def route():\n"
        "    try:\n"
        "        raise HTTPException(status_code=403, detail='no')\n"
        "    except Exception as exc:\n"
        "        raise HTTPException(status_code=500, detail='failed')\n",
        encoding="utf-8",
    )
    guard = tmp_path / "guard.py"
    guard.write_text(
        "def route():\n"
        "    try:\n"
        "        raise HTTPException(status_code=403, detail='no')\n"
        "    except HTTPException:\n"
        "        raise\n"
        "    except Exception as exc:\n"
        "        raise HTTPException(status_code=500, detail='failed')\n",
        encoding="utf-8",
    )
    assert _violations(swallow), "the rule did not catch a swallowed refusal"
    assert not _violations(guard), "the rule flagged a correctly guarded handler"
