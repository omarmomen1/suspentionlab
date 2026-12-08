"""Every route that can reach a physics solver must be gated, or say why it is not.

`solver_gate` (src/suspensionlab/backend/api/routes/solver_gate.py) is the one
declaration that a route runs a solver: trial expiry and run quota on entry, one
trial run charged on success only, plus the monthly meter and inline concurrency
cap through `inline_compute_guard`.

Three explicit lists keep the gate from failing open:

  FREE_SOLVER_ROUTES          routes that reach a physics import but run no solver
                              (declared in solver_gate.py, with a reason each).
  LEGACY_GATED_SOLVER_ROUTES  routes that already charge or meter through their own
                              path. Declared here so a new route cannot quietly join them.
  anything else               must carry `Depends(solver_gate)` on the handler, or
                              `Depends(solver_gate)` at its `include_router` call.

A solver route that is in none of those fails this test, which is the point: a new
solver endpoint cannot go live unmetered by accident. This test is a static scan
(AST), so it needs no database, no Redis and no running app.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ROUTES_DIR = REPO_ROOT / "src/suspensionlab/backend/api/routes"
MAIN_PY = REPO_ROOT / "src/suspensionlab/backend/api/main.py"
SOLVER_GATE_PY = ROUTES_DIR / "solver_gate.py"

GATE_MARKER = "solver_gate"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")
LEGACY_MARKERS = (
    "assert_trial_access",
    "record_trial_usage",
    "open_run",
    "meter_simulation",
    "assert_can_run_job",
    "assert_user_concurrency",
)

LEGACY_GATED_SOLVER_ROUTES: dict[str, str] = {
    "compare_handling_maneuver_endpoint": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "compare_lap_setups": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "compare_setups_endpoint": "charges through the run unit (open_run opens and bills the run)",
    "correlate_telemetry": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "create_telemetry_dataset_endpoint": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "cross_validate_lap_sim": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "get_handling_diagram": "charges through the run unit (open_run opens and bills the run)",
    "parameter_sweep_endpoint": "charges through the run unit (open_run opens and bills the run)",
    "race_engineer_decision_endpoint": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "run_handling_maneuver": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "run_handling_scenario": "charges through the run unit (open_run opens and bills the run)",
    "run_lap_sim": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "run_trial_simulation": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "simulate_full_car": "meters and caps inline compute itself (assert_user_concurrency + meter_simulation)",
    "simulate_half_car": "meters and caps inline compute itself (assert_user_concurrency + meter_simulation)",
    "simulate_monte_carlo": "job-orchestrated: assert_can_run_job admits it and the run unit bills it",
    "simulate_sweep": "job-orchestrated: assert_can_run_job admits it and the run unit bills it",
    "solve": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "submit_optimization": "job-orchestrated: assert_can_run_job admits it and the run unit bills it",
    "sweep_setup": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
}


def _module_physics_names(tree: ast.Module) -> set[str]:
    """Names imported from suspensionlab.physics* (or backend.services, whose
    helpers are scanned too because several solver wrappers live there)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("suspensionlab.physics") or node.module.startswith(
                "suspensionlab.backend.services"
            ):
                for alias in node.names:
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("suspensionlab.physics"):
                    names.add((alias.asname or alias.name).split(".")[0])
    return names


def _called_names(node: ast.AST) -> set[str]:
    out: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            func = sub.func
            if isinstance(func, ast.Name):
                out.add(func.id)
            elif isinstance(func, ast.Attribute):
                out.add(func.attr)
    return out


def _router_level_gated_modules() -> set[str]:
    """Route modules whose include_router call carries Depends(solver_gate)."""
    main_src = MAIN_PY.read_text()
    import_map: dict[str, str] = {}
    for match in re.finditer(
        r"from\s+suspensionlab\.backend\.api\.routes\.([\w\.]+)\s+import\s+router\s+as\s+(\w+)",
        main_src,
    ):
        import_map[match.group(2)] = match.group(1).split(".")[-1]

    gated: set[str] = set()
    for match in re.finditer(r"include_router\(", main_src):
        head = main_src[match.end(): match.end() + 600].split("app.include_router")[0]
        if GATE_MARKER not in head:
            continue
        token = re.match(r"\s*([\w\.]+)", main_src[match.end():])
        if not token:
            continue
        name = token.group(1)
        gated.add(import_map.get(name) or import_map.get(name.split(".")[0]) or name.split(".")[0])
    return gated


def _free_routes() -> dict[str, str]:
    """FREE_SOLVER_ROUTES read straight from source (no import side effects)."""
    tree = ast.parse(SOLVER_GATE_PY.read_text())
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "FREE_SOLVER_ROUTES":
            return {
                key.value: value.value
                for key, value in zip(node.value.keys, node.value.values)  # type: ignore[attr-defined]
            }
    raise AssertionError("FREE_SOLVER_ROUTES not found in solver_gate.py")


def _solver_endpoints() -> dict[str, dict]:
    """Every route handler that can reach a physics solver, one level of helper
    indirection included."""
    found: dict[str, dict] = {}
    for path in sorted(ROUTES_DIR.rglob("*.py")):
        if path.name == "solver_gate.py":
            continue
        src = path.read_text()
        try:
            tree = ast.parse(src)
        except SyntaxError:  # pragma: no cover - a broken file fails its own tests
            continue
        physics = _module_physics_names(tree)
        if not physics:
            continue
        funcs = {
            node.name: node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        for node in funcs.values():
            is_route = any(
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in HTTP_METHODS
                for dec in node.decorator_list
            )
            if not is_route:
                continue
            calls = _called_names(node)
            for name in list(calls):
                helper = funcs.get(name)
                if helper is not None and helper is not node:
                    calls |= _called_names(helper)
            if not (calls & physics):
                continue
            segment = ast.get_source_segment(src, node) or ""
            found[node.name] = {
                "gated": GATE_MARKER in segment,
                "module": path.stem,
                "legacy": [marker for marker in LEGACY_MARKERS if marker in segment],
            }
    return found


def test_every_solver_route_is_gated_or_declared():
    endpoints = _solver_endpoints()
    assert endpoints, "the route scan found no solver routes at all - the scan is broken"
    router_gated = _router_level_gated_modules()
    free = _free_routes()

    uncovered = sorted(
        name
        for name, info in endpoints.items()
        if not info["gated"]
        and info["module"] not in router_gated
        and name not in free
        and name not in LEGACY_GATED_SOLVER_ROUTES
    )
    assert uncovered == [], (
        "These routes can reach a physics solver with no trial gate, no meter and no "
        "concurrency cap. Add `gate=Depends(solver_gate)` to the handler, "
        "`Depends(solver_gate)` to its include_router call, or declare it in "
        f"FREE_SOLVER_ROUTES / LEGACY_GATED_SOLVER_ROUTES with a reason: {uncovered}"
    )


def test_legacy_list_is_exactly_what_is_on_disk():
    """The declared list cannot drift: a new route cannot join it silently, and a
    route that gains solver_gate has to be removed from it."""
    endpoints = _solver_endpoints()
    router_gated = _router_level_gated_modules()
    free = _free_routes()
    actual = {
        name
        for name, info in endpoints.items()
        if not info["gated"]
        and info["module"] not in router_gated
        and name not in free
        and info["legacy"]
    }
    assert actual == set(LEGACY_GATED_SOLVER_ROUTES), (
        f"declared-but-not-found: {sorted(set(LEGACY_GATED_SOLVER_ROUTES) - actual)}; "
        f"found-but-not-declared: {sorted(actual - set(LEGACY_GATED_SOLVER_ROUTES))}"
    )


def test_declared_lists_are_disjoint_and_reasons_are_real():
    free = _free_routes()
    assert not (set(free) & set(LEGACY_GATED_SOLVER_ROUTES))
    for name, reason in {**free, **LEGACY_GATED_SOLVER_ROUTES}.items():
        assert isinstance(reason, str) and len(reason) >= 20, f"{name} has no real reason"


def test_sensitivity_tornado_is_gated():
    """The tornado is 13 quarter-car solves per click and was the worst offender:
    it must be behind the gate, not on a free list."""
    endpoints = _solver_endpoints()
    for handler in ("sensitivity_analysis", "iso8608_heatmap"):
        assert handler in endpoints, f"{handler} not found by the route scan"
        assert handler not in _free_routes()
        assert handler not in LEGACY_GATED_SOLVER_ROUTES
    assert "sensitivity" in _router_level_gated_modules()


def test_model_validity_is_free_and_never_charged():
    """It runs no solver, and the page fires it after every simulation.

    assess_quarter_car is range checks and a static fail line over the parameters
    the caller already sent. frontend/hooks/useQuarterCarSimulation.ts:134 calls it after each solve,
    so a gate here would bill a second trial run for one click, invisibly, and
    then 403 the validity card on a page the user is still looking at. It is free
    on purpose, and this test is what keeps it that way.
    """
    endpoints = _solver_endpoints()
    assert "model_validity" in endpoints, "the route scan lost the validity handler"
    assert endpoints["model_validity"]["gated"] is False, (
        "model_validity must not carry solver_gate: it would bill a trial run for a "
        "route that computes nothing, on a page that calls it after every solve"
    )
    free = _free_routes()
    assert "model_validity" in free, "a route that is free must say so in FREE_SOLVER_ROUTES"
    assert "quarter-car page" in free["model_validity"] or "useQuarterCarSimulation" in free["model_validity"], (
        "the free declaration must record why: the page fires it after every simulation"
    )
    assert "model_validity" not in LEGACY_GATED_SOLVER_ROUTES


def test_display_paths_are_free_and_say_why():
    """Reading a result, or scoring one, must not spend a run.

    Each of these renders or scores something an earlier run already paid for, and each
    was behind `solver_gate`: the score badge on the quarter-car page billed a second
    trial run for one click, and the two GET routes billed a run for looking at a stored
    result. They are free on purpose, and this test is what keeps them that way.
    """
    endpoints = _solver_endpoints()
    free = _free_routes()

    for handler in ("submit_score", "run_decision", "twin_dyno_report"):
        assert handler in free, f"{handler} is free and must say so in FREE_SOLVER_ROUTES"
        assert handler not in LEGACY_GATED_SOLVER_ROUTES

    for handler in ("submit_score", "twin_dyno_report"):
        assert handler in endpoints, f"the route scan lost {handler}"
        assert endpoints[handler]["gated"] is False, (
            f"{handler} must not carry solver_gate: it solves nothing and is reached from a "
            "page that is already showing the result it scores or reports"
        )
