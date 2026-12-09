"""Every route that can reach a physics solver must be gated, or say why it is not.

`solver_gate` (src/suspensionlab/backend/api/routes/solver_gate.py) is the one
declaration that a route runs a solver: trial expiry and run quota on entry, one
trial run charged on success only, plus the monthly meter and inline concurrency
cap through `inline_compute_guard`.

Four explicit lists keep the gate from failing open:

  FREE_SOLVER_ROUTES          routes that reach a physics import but run no solver
                              (declared in solver_gate.py, with a reason each).
  LEGACY_GATED_SOLVER_ROUTES  routes that already charge or meter through their own
                              path. Declared here so a new route cannot quietly join them.
  KNOWN_UNGATED_SOLVER_ROUTES routes the scan can prove reach a solver with no gate,
                              no meter and no charge. Each one is an open metering
                              decision: listed here so it cannot be forgotten, and
                              pinned so the list cannot grow silently.
  anything else               must carry `Depends(solver_gate)` on the handler, or
                              `Depends(solver_gate)` at its `include_router` call.

A solver route that is in none of those fails this test, which is the point: a new
solver endpoint cannot go live unmetered by accident. This test is a static scan
(AST), so it needs no database, no Redis and no running app.

The scan follows calls by symbol, not by name. A handler that hands the work to a
service method is a solver route when that method, or anything it calls, runs a
physics solver. Before this, the scan only saw helpers defined in the same route
module, so every route that solved through a service class was invisible to it:
`compare_model_endpoint` runs the quarter-car, half-car, full-car, handling and lap
simulators through TelemetryCorrelationService.compare_measured_vs_model and the
scan called it a non-solver.
"""

from __future__ import annotations

import ast
import functools
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ROUTES_DIR = REPO_ROOT / "src/suspensionlab/backend/api/routes"
SERVICES_DIR = REPO_ROOT / "src/suspensionlab/backend/services"
MAIN_PY = REPO_ROOT / "src/suspensionlab/backend/api/main.py"
SOLVER_GATE_PY = ROUTES_DIR / "solver_gate.py"

GATE_MARKER = "solver_gate"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")
LEGACY_MARKERS = (
    "assert_trial_access",
    "record_trial_usage",
    "charge_run_once",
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
    # Found by following calls into the service layer. These were always charging;
    # the old scan could not see them because the physics call was two hops away.
    "run_experiment": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "run_trial_experiment": "charges the trial directly (assert_trial_access + record_trial_usage in the handler)",
    "run_trial_handling_endpoint": "charges inside the service (TrialService.run_trial_handling asserts and records trial usage)",
    "run_trial_kinematics_endpoint": "charges inside the service (TrialService.run_trial_kinematics asserts and records trial usage)",
    "run_trial_lapsim_endpoint": "charges inside the service (TrialService.run_trial_lapsim asserts and records trial usage)",
    "run_trial_pareto_optimization_endpoint": (
        "charges inside the service (TrialService.run_trial_pareto_optimization asserts and records trial usage)"
    ),
}

# Routes the scan can prove reach a physics solver with no gate, no meter and no
# charge. Every entry is an open metering decision for the owner of the pricing
# question, not an exemption: nothing here says the route should be free. The
# reasons record the call chain the scan followed, so the decision starts from the
# code rather than from a name.
KNOWN_UNGATED_SOLVER_ROUTES: dict[str, str] = {
    "compare_model_endpoint": (
        "runs run_quarter_car_analysis, run_half_car_analysis, run_full_car_analysis, "
        "simulate_lap and simulate_maneuver through "
        "TelemetryCorrelationService.compare_measured_vs_model; no gate, no meter, no charge"
    ),
    "get_correlation_cockpit_endpoint": (
        "GET that runs run_quarter_car_analysis through "
        "TelemetryCorrelationService.get_correlation_cockpit; no gate, no meter, no charge"
    ),
    "get_channel_detail_endpoint": (
        "GET that runs run_quarter_car_analysis and run_half_car_analysis through "
        "TelemetryCorrelationService.get_channel_detail; no gate, no meter, no charge"
    ),
    "execute_simulation_endpoint": (
        "runs run_quarter_car_analysis through "
        "EngineeringDecisionLoopService.execute_simulation; no gate, no meter, no charge"
    ),
    "run_optimization_endpoint": (
        "runs run_quarter_car_analysis through "
        "EngineeringDecisionLoopService.run_optimization; no gate, no meter, no charge"
    ),
    "retry_experiment": (
        "re-runs the model through ExperimentService.retry_experiment, which calls "
        "evaluate_simulation_kpis and then run_quarter_car_analysis; no gate, no meter, no charge"
    ),
    "compare_setups": (
        "runs run_quarter_car_analysis through ExperimentService.compare_setups -> "
        "evaluate_simulation_kpis; no gate, no meter, no charge"
    ),
    "batch_optimize": (
        "runs run_quarter_car_analysis and SuspensionParetoOptimizer through "
        "ExperimentService.batch_optimize_pareto; no gate, no meter, no charge"
    ),
    "register_trial": (
        "TrialService.create_trial_organization runs evaluate_simulation_kpis, which "
        "calls run_quarter_car_analysis, while seeding a new trial; no gate, no meter, no charge"
    ),
    "get_evaluation_workspace": (
        "GET that reaches TrialService.get_evaluation_workspace, which calls "
        "evaluate_simulation_kpis and then run_quarter_car_analysis; no gate, no meter, no charge"
    ),
    "get_trial_setups_endpoint": (
        "GET that reaches TrialService.get_trial_setups, which calls "
        "evaluate_simulation_kpis and then run_quarter_car_analysis; no gate, no meter, no charge"
    ),
    "get_trial_telemetry_endpoint": (
        "GET that reaches TrialService.get_evaluation_workspace, which calls "
        "evaluate_simulation_kpis and then run_quarter_car_analysis; no gate, no meter, no charge"
    ),
    "import_cae_run_endpoint": (
        "reaches resolve_corner_masses only, which resolves corner masses from the "
        "caller's numbers and runs no ODE, through "
        "CaeIntegrationService.import_and_normalize_external_run; no gate, no meter, no charge"
    ),
}


def _module_physics_names(tree: ast.Module, include_services: bool = True) -> set[str]:
    """Names imported from suspensionlab.physics* (or backend.services, whose
    helpers are scanned too because several solver wrappers live there)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("suspensionlab.physics") or (
                include_services and node.module.startswith("suspensionlab.backend.services")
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


@functools.lru_cache(maxsize=None)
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
        head = main_src[match.end() : match.end() + 600].split("app.include_router")[0]
        if GATE_MARKER not in head:
            continue
        token = re.match(r"\s*([\w\.]+)", main_src[match.end() :])
        if not token:
            continue
        name = token.group(1)
        gated.add(import_map.get(name) or import_map.get(name.split(".")[0]) or name.split(".")[0])
    return gated


@functools.lru_cache(maxsize=None)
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


class _Module:
    """One parsed backend module: its imports, its functions, its classes."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.src = path.read_text()
        self.tree = ast.parse(self.src)
        self._index()

    @classmethod
    def from_source(cls, source: str, path: Path) -> "_Module":
        """A module built from a source string, for synthetic scan cases."""
        module = cls.__new__(cls)
        module.path = path
        module.src = source
        module.tree = ast.parse(source)
        module._index()
        return module

    def _index(self) -> None:
        self.imports: dict[str, tuple[str, str]] = {}
        self.funcs: dict[str, ast.AST] = {}
        self.classes: dict[str, dict[str, ast.AST]] = {}
        for node in self.tree.body:
            if isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    self.imports[alias.asname or alias.name] = (node.module, alias.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self.classes[node.name] = {
                    member.name: member
                    for member in node.body
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                }

    @property
    def dotted(self) -> str:
        return str(self.path.relative_to(REPO_ROOT / "src").with_suffix("")).replace("/", ".")


@functools.lru_cache(maxsize=None)
def _backend_modules() -> dict[str, _Module]:
    """Route modules and service modules, keyed by dotted module path."""
    modules: dict[str, _Module] = {}
    for directory in (ROUTES_DIR, SERVICES_DIR):
        for path in sorted(directory.rglob("*.py")):
            if path.name == "solver_gate.py":
                continue
            try:
                module = _Module(path)
            except SyntaxError as exc:
                # A file the scan cannot read must stop the scan. Skipping it used to
                # shrink the list in silence, and a route module that drops out of the
                # list is a route nothing here protects any more.
                raise AssertionError(f"the route scan cannot parse {path}: {exc}") from exc
            modules[module.dotted] = module
    return modules


def _route_modules() -> list["_Module"]:
    """The modules in the route package that the scan enumerates."""
    return [module for module in _backend_modules().values() if ROUTES_DIR in module.path.parents]


def _module_functions(module: "_Module") -> dict[str, ast.AST]:
    return {
        node.name: node
        for node in ast.walk(module.tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _is_route_handler(node: ast.AST) -> bool:
    return any(
        isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr in HTTP_METHODS
        for dec in getattr(node, "decorator_list", [])
    )


def _route_handlers_with_nodes() -> list[tuple["_Module", ast.AST]]:
    """Every route handler the scan enumerates, as (module, node).

    One per module and handler name, which is how `_solver_endpoints` walks them, so a
    test can compare this list against the files on disk.
    """
    return [
        (module, node)
        for module in _route_modules()
        for node in _module_functions(module).values()
        if _is_route_handler(node)
    ]


def _handed_to_wrapper(node: ast.AST) -> set[str]:
    """Names handed to a wrapper that runs them: `bounded_run(solve, ...)`."""
    out: set[str] = set()
    for sub in ast.walk(node):
        if not (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)):
            continue
        if sub.func.id not in INVOKES_CALLABLE_ARGUMENT:
            continue
        for arg in list(sub.args) + [keyword.value for keyword in sub.keywords]:
            if isinstance(arg, ast.Name):
                out.add(arg.id)
    return out


#: Calls that run the callable they are handed. The scan follows the callable
#: argument of these, because a solve handed to one of them still runs on the
#: request path: `bounded_run(seeded_evaluation_kpis, ...)` reaches the solver
#: exactly as `seeded_evaluation_kpis(...)` would, and before this the scan lost
#: the edge at the wrapper boundary and called the route a non-solver route.
INVOKES_CALLABLE_ARGUMENT = {"bounded_run", "run_in_executor", "partial", "run_locked"}


def _resolve_symbol(
    module: _Module,
    expr: ast.expr,
    enclosing_class: str | None,
    modules: dict[str, _Module],
) -> list[tuple[_Module, ast.AST, str, str | None]]:
    """Resolve one name or attribute to the function it names, or to nothing."""
    if isinstance(expr, ast.Name):
        if expr.id in module.funcs:
            return [(module, module.funcs[expr.id], expr.id, None)]
        if expr.id in module.imports:
            module_name, original = module.imports[expr.id]
            target = modules.get(module_name)
            if target is not None and original in target.funcs:
                label = f"{target.path.stem}.{original}"
                return [(target, target.funcs[original], label, None)]
        return []
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        base = expr.value
        if base.id == "self" and enclosing_class:
            member = module.classes.get(enclosing_class, {}).get(expr.attr)
            if member is not None:
                return [(module, member, f"self.{expr.attr}", enclosing_class)]
            return []
        if base.id in module.imports:
            module_name, original = module.imports[base.id]
            target = modules.get(module_name)
            if target is not None and original in target.classes:
                member = target.classes[original].get(expr.attr)
                if member is not None:
                    return [(target, member, f"{original}.{expr.attr}", original)]
    return []


def _resolved_callees(
    module: _Module,
    call: ast.Call,
    enclosing_class: str | None,
    modules: dict[str, _Module],
) -> list[tuple[_Module, ast.AST, str, str | None]]:
    """What a call resolves to, by symbol rather than by name.

    Two forms resolve: a bare name (a function in this module, or one imported from
    another backend module) and an attribute on `self` or on an imported class (a
    method). Anything else resolves to nothing, so the scan never guesses.
    """
    return _resolve_symbol(module, call.func, enclosing_class, modules)


def _call_name(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _invoked_callable_arguments(
    module: _Module,
    call: ast.Call,
    enclosing_class: str | None,
    modules: dict[str, _Module],
) -> list[tuple[_Module, ast.AST, str, str | None]]:
    """The callable a wrapper call runs, resolved. Empty for any other call."""
    if _call_name(call) not in INVOKES_CALLABLE_ARGUMENT:
        return []
    resolved: list[tuple[_Module, ast.AST, str, str | None]] = []
    for arg in list(call.args) + [kw.value for kw in call.keywords]:
        if isinstance(arg, (ast.Name, ast.Attribute)):
            resolved.extend(_resolve_symbol(module, arg, enclosing_class, modules))
    return resolved


def _reached_functions(
    module: _Module,
    node: ast.AST,
    modules: dict[str, _Module],
) -> list[tuple[_Module, ast.AST, str]]:
    """Every function a handler can reach by following resolved calls, itself first."""
    reached: list[tuple[_Module, ast.AST, str]] = []
    queue: list[tuple[_Module, ast.AST, str, str | None]] = [(module, node, node.name, None)]
    seen: set[int] = set()
    while queue:
        current_module, current, label, enclosing_class = queue.pop(0)
        if id(current) in seen:
            continue
        seen.add(id(current))
        reached.append((current_module, current, label))
        for call in ast.walk(current):
            if not isinstance(call, ast.Call):
                continue
            for target_module, target, target_label, target_class in _resolved_callees(
                current_module, call, enclosing_class, modules
            ) + _invoked_callable_arguments(current_module, call, enclosing_class, modules):
                if target is not current:
                    queue.append((target_module, target, target_label, target_class))
    return reached


@functools.lru_cache(maxsize=None)
def _solver_endpoints() -> dict[str, dict]:
    """Every route handler that can reach a physics solver.

    A handler counts two ways:

      * the original heuristic: a name it calls, one level of same-module helper
        indirection included, is imported from suspensionlab.physics* or
        suspensionlab.backend.services at module level;
      * the resolved walk: following its calls by symbol into this module and into
        backend/services reaches a function whose body calls a physics name.

    The second is what catches a route that solves through a service class method.
    """
    modules = _backend_modules()
    physics_cache: dict[str, set[str]] = {}
    calls_cache: dict[int, set[str]] = {}

    def physics_of(module: _Module, include_services: bool) -> set[str]:
        key = f"{module.dotted}|{include_services}"
        if key not in physics_cache:
            physics_cache[key] = _module_physics_names(module.tree, include_services=include_services)
        return physics_cache[key]

    def calls_of(node: ast.AST) -> set[str]:
        if id(node) not in calls_cache:
            calls_cache[id(node)] = _called_names(node)
        return calls_cache[id(node)]

    found: dict[str, dict] = {}
    for module in _route_modules():
        src = module.src
        physics = physics_of(module, include_services=True)
        funcs = _module_functions(module)
        for node in funcs.values():
            if not _is_route_handler(node):
                continue

            calls = set(calls_of(node))
            for name in list(calls):
                helper = funcs.get(name)
                if helper is not None and helper is not node:
                    calls |= calls_of(helper)
            # A solver handed to a wrapper still runs on the request path, and the
            # handler may have imported it inside its own body rather than at module
            # level. `physics_of` reads imports anywhere in the tree, so this sees it.
            heuristic = bool((calls | _handed_to_wrapper(node)) & physics) if physics else False

            reached = _reached_functions(module, node, modules)
            solver_call = ""
            for reached_module, reached_node, label in reached:
                hits = sorted(calls_of(reached_node) & physics_of(reached_module, include_services=False))
                if hits:
                    solver_call = f"{label} calls {', '.join(hits)}"
                    break
            if not (heuristic or solver_call):
                continue

            segment = ast.get_source_segment(src, node) or ""
            markers = {marker for marker in LEGACY_MARKERS if marker in segment}
            for reached_module, reached_node, _label in reached:
                reached_segment = ast.get_source_segment(reached_module.src, reached_node) or ""
                markers |= {marker for marker in LEGACY_MARKERS if marker in reached_segment}

            found[node.name] = {
                "gated": GATE_MARKER in segment,
                "module": module.path.stem,
                "legacy": sorted(markers),
                "solver_call": solver_call or "physics import reached from the handler",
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
        and name not in KNOWN_UNGATED_SOLVER_ROUTES
    )
    assert uncovered == [], (
        "These routes can reach a physics solver with no trial gate, no meter and no "
        "concurrency cap. Add `gate=Depends(solver_gate)` to the handler, "
        "`Depends(solver_gate)` to its include_router call, or declare it in "
        "FREE_SOLVER_ROUTES / LEGACY_GATED_SOLVER_ROUTES / KNOWN_UNGATED_SOLVER_ROUTES "
        f"with a reason: {uncovered}"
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
        if not info["gated"] and info["module"] not in router_gated and name not in free and info["legacy"]
    }
    assert actual == set(LEGACY_GATED_SOLVER_ROUTES), (
        f"declared-but-not-found: {sorted(set(LEGACY_GATED_SOLVER_ROUTES) - actual)}; "
        f"found-but-not-declared: {sorted(actual - set(LEGACY_GATED_SOLVER_ROUTES))}"
    )


def test_declared_lists_are_disjoint_and_reasons_are_real():
    free = _free_routes()
    assert not (set(free) & set(LEGACY_GATED_SOLVER_ROUTES))
    assert not (set(free) & set(KNOWN_UNGATED_SOLVER_ROUTES))
    assert not (set(LEGACY_GATED_SOLVER_ROUTES) & set(KNOWN_UNGATED_SOLVER_ROUTES))
    for name, reason in {**free, **LEGACY_GATED_SOLVER_ROUTES, **KNOWN_UNGATED_SOLVER_ROUTES}.items():
        assert isinstance(reason, str) and len(reason) >= 20, f"{name} has no real reason"


def test_known_ungated_list_is_exactly_what_is_on_disk():
    """The open-decision list cannot drift in either direction.

    A route that gains the gate, the meter or a charge has to leave this list, and a
    route that reaches a solver with nothing in front of it has to be named here
    rather than appearing silently. This is the list the metering decision starts
    from, so it has to describe the code as it is.
    """
    endpoints = _solver_endpoints()
    router_gated = _router_level_gated_modules()
    free = _free_routes()
    actual = {
        name
        for name, info in endpoints.items()
        if not info["gated"]
        and info["module"] not in router_gated
        and name not in free
        and name not in LEGACY_GATED_SOLVER_ROUTES
        and not info["legacy"]
    }
    assert actual == set(KNOWN_UNGATED_SOLVER_ROUTES), (
        f"declared-but-not-found: {sorted(set(KNOWN_UNGATED_SOLVER_ROUTES) - actual)}; "
        f"found-but-not-declared: {sorted(actual - set(KNOWN_UNGATED_SOLVER_ROUTES))}"
    )


def test_the_scan_follows_a_call_into_a_service_class():
    """A route that delegates the solve to a service method is still a solver route.

    compare_model_endpoint has no gate, no meter and no charge, and it runs the
    quarter-car, half-car, full-car, handling and lap simulators inside
    TelemetryCorrelationService.compare_measured_vs_model. The physics call is two
    hops from the route, so the old scan, which only followed helpers defined in the
    route module itself, classified it as a route that runs no solver. If this test
    fails, the scan has gone back to looking one hop deep and every route that
    delegates to a service is unmetered and unnoticed again.
    """
    endpoints = _solver_endpoints()
    assert "compare_model_endpoint" in endpoints, "the scan lost the service-indirection route"
    info = endpoints["compare_model_endpoint"]
    assert info["gated"] is False
    assert "compare_measured_vs_model" in info["solver_call"], (
        f"the scan did not follow the call into the service: {info['solver_call']}"
    )
    assert "compare_model_endpoint" in KNOWN_UNGATED_SOLVER_ROUTES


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


def test_model_validity_mount_carries_no_metering_guard():
    """Free has to mean free at the mount too, not only in the free list.

    The handler carried no solver_gate, so the test above passed while api/main.py mounted the
    router with inline_compute_guard, which meters a monthly simulation on entry. The mount must
    use the cap-only guard (see tests/test_free_route_costs_nothing_keeps_cap.py for the
    behavioural proof that monthly usage does not move).
    """
    import ast
    import inspect

    from suspensionlab.backend.api import main as api_main

    tree = ast.parse(inspect.getsource(api_main))
    mounts = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "include_router"
            and node.args
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "model_validity_router"
        ):
            guards = set()
            for kw in node.keywords:
                if kw.arg == "dependencies":
                    for dep in ast.walk(kw.value):
                        if isinstance(dep, ast.Call) and getattr(dep.func, "id", "") == "Depends" and dep.args:
                            guards.add(ast.unparse(dep.args[0]))
            mounts.append(guards)
    assert len(mounts) == 2, "the validity router is mounted twice (prefixed and bare)"
    for guards in mounts:
        assert "inline_compute_guard" not in guards, "the validity mount is metered by the inline guard"
        assert "inline_cap_only_guard" in guards, "the validity mount lost its concurrency cap"


# ── The wrapper boundary ──────────────────────────────────────────────────────
#
# A callable handed to a wrapper still runs. When #400 moved the trial seeds onto
# bounded_run, the scan lost the edge at that boundary and a route that still
# solves on a cold memo stopped being seen as a solver route. This case fails
# before the wrapper following and passes after it, so the next wrapper cannot
# reopen the hole silently.

_PROBE_SOLVER = """
from suspensionlab.physics.quarter_car import run_quarter_car_analysis


def probe_solve():
    return run_quarter_car_analysis({})
"""

_PROBE_ROUTE = """
import functools

from suspensionlab.backend.core.compute_governance import bounded_run
from suspensionlab.backend.services.probe_solver import probe_solve


async def probe_route():
    return await bounded_run(probe_solve)


async def probe_route_through_partial():
    return await bounded_run(functools.partial(probe_solve))
"""


def _probe_modules():
    service = _Module.from_source(
        _PROBE_SOLVER,
        REPO_ROOT / "src/suspensionlab/backend/services/probe_solver.py",
    )
    route = _Module.from_source(
        _PROBE_ROUTE,
        REPO_ROOT / "src/suspensionlab/backend/api/routes/probe_routes.py",
    )
    return route, {"suspensionlab.backend.services.probe_solver": service}


def test_a_solver_reached_only_through_a_wrapper_is_still_followed():
    route, modules = _probe_modules()
    reached = {label for _, _, label in _reached_functions(route, route.funcs["probe_route"], modules)}
    # probe_solve is the solver wrapper: it is imported from the services module,
    # and its own body is where the physics call lives. Reaching it is the edge
    # that bounded_run used to hide.
    assert any(label.endswith("probe_solve") for label in reached), reached


def test_the_same_route_is_invisible_without_the_wrapper_rule(monkeypatch):
    """Negative control: remove the wrapper rule and the edge is gone again."""
    monkeypatch.setattr(sys.modules[__name__], "INVOKES_CALLABLE_ARGUMENT", frozenset())
    route, modules = _probe_modules()
    reached = {label for _, _, label in _reached_functions(route, route.funcs["probe_route"], modules)}
    assert not any(label.endswith("probe_solve") for label in reached), reached


def test_functools_partial_inside_a_wrapper_is_followed_too():
    route, modules = _probe_modules()
    reached = {label for _, _, label in _reached_functions(route, route.funcs["probe_route_through_partial"], modules)}
    assert any(label.endswith("probe_solve") for label in reached), reached

def test_the_scan_sees_every_route_module_and_handler():
    """A module the scan cannot see is a route nothing here protects.

    The scan reads the route package from disk. A file it cannot parse fails the scan
    rather than dropping out of it, and every handler the package declares has to be
    one the scan enumerates: a smaller list is not an answer.
    """
    on_disk = {path for path in ROUTES_DIR.rglob("*.py") if path.name != "solver_gate.py"}
    scanned = {module.path for module in _route_modules()}
    assert on_disk == scanned, (
        f"the route scan cannot see {sorted(str(path) for path in on_disk - scanned)}"
    )

    declared = {
        (module.path, node.name)
        for module in _route_modules()
        for node in ast.walk(module.tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_route_handler(node)
    }
    enumerated = {(module.path, node.name) for module, node in _route_handlers_with_nodes()}
    assert declared == enumerated, (
        f"the scan enumerates handlers the files do not declare, or misses some: "
        f"{sorted(enumerated ^ declared)}"
    )


def _solver_names_handed_to_a_wrapper(node: ast.AST) -> set[str]:
    """The wrapper rule, restated here on purpose.

    These guards must not ask the scan what to look for: a scan that has gone blind
    would then decide its own test passes. This reads the handler the same way a
    reviewer would, from the source, and the scan has to agree with it.
    """
    out: set[str] = set()
    for sub in ast.walk(node):
        if not (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)):
            continue
        if sub.func.id not in INVOKES_CALLABLE_ARGUMENT:
            continue
        for arg in list(sub.args) + [keyword.value for keyword in sub.keywords]:
            if isinstance(arg, ast.Name):
                out.add(arg.id)
    return out


def test_a_solver_handed_to_a_wrapper_is_never_silently_missed():
    """A handler that hands a physics or services name to bounded_run, partial or
    run_in_executor runs that solver on the request path, whether it imported the name
    at module level or inside its own body.

    twin_dyno_report was lost exactly this way: the handler imported assess_quarter_car
    inside the function and handed it to bounded_run, so the scan called the route a
    non-solver route and the guard that exists to stop ungated solver routes could not
    see it. This test fails if that blindness comes back for any route.
    """
    endpoints = _solver_endpoints()
    missed = sorted(
        f"{module.path.stem}.{node.name}"
        for module, node in _route_handlers_with_nodes()
        if _solver_names_handed_to_a_wrapper(node) & _module_physics_names(module.tree, include_services=True)
        and node.name not in endpoints
    )
    assert missed == [], (
        f"the route scan went blind to {missed}: each of these hands a solver to a "
        "wrapper, so each runs one, and none of them is in the scan"
    )


def test_a_route_declared_free_does_not_hand_a_solver_to_the_meter():
    """FREE_SOLVER_ROUTES says a route charges nothing, and bounded_run is what charges.

    A free route that hands its solver to bounded_run is billing a run while the list
    says it does not, and no dependency check can see that from the signature.
    """
    free = _free_routes()
    charged = sorted(
        f"{module.path.stem}.{node.name}"
        for module, node in _route_handlers_with_nodes()
        if node.name in free
        and _solver_names_handed_to_a_wrapper(node) & _module_physics_names(module.tree, include_services=True)
    )
    assert charged == [], (
        f"{charged} are declared free but hand their solver to a wrapper that meters it"
    )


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
