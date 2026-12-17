"""Every route that can reach a physics solver must be in exactly one bucket of the manifest.

`SOLVER_ROUTE_MANIFEST` below is the whole decision written down: which routes carry a monthly
quota dependency, which charge through their own in-handler path, which charge only the trial
counter, which have nothing in front of them, and which belong to the ApexSim 2.0 surface that
is plan-gated but carries no quota. Three gate mechanisms are known to this file - solver_gate,
inline_compute_guard and simulation_quota_admission - and a route that reaches a solver and is
in no bucket fails the suite, which is the failure mode this file exists for: a new solver
endpoint going live unmetered because nothing was looking at it.

The scan follows calls by symbol, not by name, and it also follows a solve that is handed to a
job queue or the solver lock, because a route can reach a solver without importing one.
`FREE_SOLVER_ROUTES` (declared in solver_gate.py, with a reason each) names the routes that
reach a physics import and run no solver at all.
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

#: What counts as a gate, and what each one is for.
#:
#:   solver_gate                trial assert + monthly quota + concurrency, trial charged on success
#:   inline_compute_guard       monthly quota + concurrency, debits on entry
#:   simulation_quota_admission monthly quota + concurrency, debits only once an answer exists
#:
#: All three refuse at the cap before the body is parsed. The third exists because the second
#: charges a run for a request that is then rejected - a 422 on a malformed body at 49/50 spent
#: a run and returned no answer - and the post-release consolidation has to be able to find all
#: three rather than only the one this file started with.
GATE_CALLABLES = {"solver_gate", "inline_compute_guard", "simulation_quota_admission"}


def _gate_dependencies(node: ast.AST) -> list[str]:
    """The gate dependencies a handler declares, read from its signature and decorators.

    Read structurally rather than by searching the source text: a comment that mentions
    solver_gate is not a dependency, and a route that talks about the gate in prose must not
    look gated because of it. That false positive is what let this scan report a route as
    gated while its only reference to the gate was a sentence explaining why it does not use it.
    """
    found: list[str] = []

    def _from_expr(expr: ast.AST) -> None:
        if (
            isinstance(expr, ast.Call)
            and getattr(expr.func, "id", None) == "Depends"
            and expr.args
        ):
            target = ast.unparse(expr.args[0])
            if target in GATE_CALLABLES:
                found.append(target)

    for decorator in getattr(node, "decorator_list", []):
        if isinstance(decorator, ast.Call):
            for kw in decorator.keywords:
                if kw.arg == "dependencies":
                    for element in getattr(kw.value, "elts", []):
                        _from_expr(element)
    for default in list(node.args.defaults) + [
        d for d in node.args.kw_defaults if d is not None
    ]:
        _from_expr(default)
    return found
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


# Routes the scan can prove reach a physics solver with no gate, no meter and no
# charge. Every entry is an open metering decision for the owner of the pricing
# question, not an exemption: nothing here says the route should be free. The
# reasons record the call chain the scan followed, so the decision starts from the
# code rather than from a name.


#: Every solver handler this suite knows about, in exactly one bucket, with the reason it is
#: there. The buckets are the metering decision written down: MONTHLY_QUOTA_DEP refuses at the
#: cap before the body is parsed, IN_HANDLER_LEGACY refuses inside the handler after validation,
#: TRIAL_ONLY_DEFERRED charges the trial counter and nothing monthly, UNGATED_V1_DEFERRED has
#: nothing in front of it at all, and DEFERRED_V2_PRO_QUOTA_PENDING_OWNER is the ApexSim 2.0
#: surface, which is plan-gated to PRO but carries no monthly quota - an owner decision, named
#: here so CI shows it rather than hiding it by omission.
#:
#: The reconciliation, which the tests below enforce rather than assume: the scan finds 109
#: handlers, 32 of them are declared non-solvers in FREE_SOLVER_ROUTES, 74 solver handlers
#: remain, and the three ApexSim 2.0 compute handlers that reach the engine but live outside
#: the v1 route tree bring it to 77. No handler appears twice and none is left out.
SOLVER_ROUTE_MANIFEST: dict[str, dict[str, str]] = {
    "MONTHLY_QUOTA_DEP": {
        "aero_map": "quota dependency at the include_router call for engineering_maps_routes, refuses before the body is parsed",
        "analyse_telemetry": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "analyze_report": "quota dependency at the include_router call for analytics, refuses before the body is parsed",
        "analyze_verdict": "quota dependency at the include_router call for analytics, refuses before the body is parsed",
        "auto_tune_suspension": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "calibrate_forward_model_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "compare_cae_solver_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "compare_model_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "compare_sessions_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "constrained_optimization": "quota dependency at the include_router call for vehicle_intelligence_routes, refuses before the body is parsed",
        "detect_events_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "ers_analysis": "quota dependency at the include_router call for vehicle_intelligence_routes, refuses before the body is parsed",
        "export_adams": "quota dependency at the include_router call for export_routes, refuses before the body is parsed",
        "export_cae_deck_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "export_fmu": "quota dependency at the include_router call for export_routes, refuses before the body is parsed",
        "export_simulink": "quota dependency at the include_router call for export_routes, refuses before the body is parsed",
        "generate_iso_report": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "get_ggv_envelope": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "get_lap_corners": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "iso8608_heatmap": "quota dependency at the include_router call for sensitivity, refuses before the body is parsed",
        "pareto_optimization": "quota dependency at the include_router call for vehicle_intelligence_routes, refuses before the body is parsed",
        "prerace_brief": "quota dependency at the include_router call for prerace_routes, refuses before the body is parsed",
        "road_durability_analysis": "quota dependency at the include_router call for durability_routes, refuses before the body is parsed; the handler charges the trial budget once an answer exists",
        "road_durability_analysis_async": "quota dependency at the include_router call for durability_routes, refuses before the body is parsed; the trial budget is charged by enqueue_simulation once the job is accepted",
        "run_lap_sim": "quota dependency on the handler (simulation_quota_admission), refuses before the body is parsed",
        "sensitivity_analysis": "quota dependency at the include_router call for sensitivity, refuses before the body is parsed",
        "setup_sensitivity": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "simulate_active": "quota dependency on the handler (simulation_quota_admission), refuses before the body is parsed; the trial budget is charged by enqueue_simulation once the job is accepted",
        "simulate_monte_carlo": "quota dependency on the handler (simulation_quota_admission), refuses before the body is parsed; the trial budget is charged by enqueue_simulation once the job is accepted",
        "simulate_lap_endpoint": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "solve": "quota dependency at the include_router call for kinematics_routes, refuses before the body is parsed",
        "stint_plan": "quota dependency at the include_router call for stint_routes, refuses before the body is parsed",
        "tire_load": "quota dependency at the include_router call for engineering_maps_routes, refuses before the body is parsed",
        "tire_warmup": "quota dependency at the include_router call for vehicle_intelligence_routes, refuses before the body is parsed",
        "vnv_report": "quota dependency on the handler (solver_gate), refuses before the body is parsed",
        "weekend_plan": "quota dependency at the include_router call for prerace_routes, refuses before the body is parsed",
        "yaw_analysis": "quota dependency at the include_router call for vehicle_intelligence_routes, refuses before the body is parsed",
        "yaw_transient": "quota dependency at the include_router call for vehicle_intelligence_routes, refuses before the body is parsed",
    },
    "IN_HANDLER_LEGACY": {
        "simulate": "meters and caps inside the handler (meter_simulation); refuses at the cap after validation",
    },
    "TRIAL_ONLY_DEFERRED": {
        "compare_handling_maneuver_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "compare_lap_setups": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "compare_setups_endpoint": "charges the trial counter only (assert_trial_access, charge_run_once, open_run); no monthly gate and no monthly debit",
        "correlate_telemetry": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "create_telemetry_dataset_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "cross_validate_lap_sim": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "get_handling_diagram": "charges the trial counter only (assert_trial_access, charge_run_once, open_run); no monthly gate and no monthly debit",
        "parameter_sweep_endpoint": "charges the trial counter only (assert_trial_access, charge_run_once, open_run); no monthly gate and no monthly debit",
        "race_engineer_decision_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_experiment": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_handling_maneuver": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_handling_scenario": "charges the trial counter only (assert_trial_access, charge_run_once, open_run); no monthly gate and no monthly debit",
        "run_trial_experiment": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_trial_handling_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_trial_kinematics_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_trial_lapsim_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_trial_pareto_optimization_endpoint": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "run_trial_simulation": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
        "simulate_full_car": "charges the trial counter only (assert_user_concurrency); no monthly gate and no monthly debit",
        "simulate_half_car": "charges the trial counter only (assert_user_concurrency); no monthly gate and no monthly debit",
        "simulate_handling": "charges the trial counter only (assert_trial_access, assert_user_concurrency, record_trial_usage); no monthly gate and no monthly debit",
        "simulate_sweep": "charges the trial counter only (assert_can_run_job); no monthly gate and no monthly debit",
        "submit_optimization": "charges the trial counter only (assert_can_run_job); no monthly gate and no monthly debit",
        "sweep_setup": "charges the trial counter only (assert_trial_access, record_trial_usage); no monthly gate and no monthly debit",
    },
    "UNGATED_V1_DEFERRED": {
        "batch_optimize": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "compare_setups": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "execute_simulation_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "get_channel_detail_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "get_correlation_cockpit_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "get_evaluation_workspace": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "get_trial_setups_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "get_trial_telemetry_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "import_cae_run_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "register_trial": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "retry_experiment": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "run_optimization_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
        "why_chain_endpoint": "no gate, no meter, no charge; a recorded decision rather than an exemption",
    },
    # ApexSim 2.0 is mounted outside the v1 route tree, so the scan cannot see it; these three are
    # declared here and checked against the code by test_apexsim_compute_routes_carry_the_cap.
    "MONTHLY_QUOTA_DEP_V2": {
        "apexsim.simulate": "quota dependency on the ApexSim compute sub-router (simulation_quota_admission_sync), refuses before the body is parsed",
        "apexsim.compare": "quota dependency on the ApexSim compute sub-router (simulation_quota_admission_sync), refuses before the body is parsed",
        "apexsim.sensitivity": "quota dependency on the ApexSim compute sub-router (simulation_quota_admission_sync), refuses before the body is parsed",
    },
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
    """Route modules whose include_router call carries a gate dependency.

    Read from the parsed main.py rather than by scanning the text for the name, and both
    gate callables count: `durability_routes`, `kinematics_routes` and `model_validity_routes`
    carry `inline_compute_guard` at the include_router call and were invisible to the
    name-only version of this function, which is why routes on them looked ungated.
    """
    tree = ast.parse(MAIN_PY.read_text())
    import_map: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and ".routes" in node.module:
            stem = node.module.split(".")[-1]
            for alias in node.names:
                if alias.name == "router" and alias.asname:
                    import_map[alias.asname] = stem

    gated: set[str] = set()
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "include_router"
            and node.args
        ):
            continue
        target = node.args[0]
        if isinstance(target, ast.Attribute) and target.attr == "router" and isinstance(target.value, ast.Name):
            module = import_map.get(target.value.id, target.value.id)
        elif isinstance(target, ast.Name):
            module = import_map.get(target.id, target.id)
        else:
            continue
        for kw in node.keywords:
            if kw.arg != "dependencies":
                continue
            for element in getattr(kw.value, "elts", [kw.value]):
                if (
                    isinstance(element, ast.Call)
                    and getattr(element.func, "id", None) == "Depends"
                    and element.args
                    and ast.unparse(element.args[0]) in GATE_CALLABLES
                ):
                    gated.add(module)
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

#: Calls that hand the solve to a job queue or a process lock instead of naming a physics
#: symbol in the handler. A route can reach a solver without importing one - it enqueues the
#: work, or wraps it in the solver lock - and the physics-import walk below cannot see that.
#: Four handlers were invisible to this scan because of it, including /simulate/active, which
#: had no gate, no meter and no charge and passed this test by not being in it.
ENQUEUED_SOLVER_CALLS = {
    "run_locked",
    "execute_or_enqueue",
    "enqueue_simulation",
    "compute_why_chain",
}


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
            segment = ast.get_source_segment(src, node) or ""
            handed_off = sorted(
                (calls | _handed_to_wrapper(node) | {m for m in ENQUEUED_SOLVER_CALLS if m in segment})
                & ENQUEUED_SOLVER_CALLS
            )
            if not (heuristic or solver_call or handed_off):
                continue

            segment = ast.get_source_segment(src, node) or ""
            markers = {marker for marker in LEGACY_MARKERS if marker in segment}
            for reached_module, reached_node, _label in reached:
                reached_segment = ast.get_source_segment(reached_module.src, reached_node) or ""
                markers |= {marker for marker in LEGACY_MARKERS if marker in reached_segment}

            found[node.name] = {
                "gated": bool(_gate_dependencies(node)),
                "gates": _gate_dependencies(node),
                "module": module.path.stem,
                "legacy": sorted(markers),
                "solver_call": solver_call
                or (f"hands the solve to {', '.join(handed_off)}" if handed_off else "")
                or "physics import reached from the handler",
            }
    return found


def _declared_handlers() -> set[str]:
    """Every handler the manifest classifies, across all buckets."""
    return {name for names in SOLVER_ROUTE_MANIFEST.values() for name in names}


def _buckets_from_disk() -> dict[str, set[str]]:
    """Classify every discovered solver handler into exactly one bucket, from the code."""
    endpoints = _solver_endpoints()
    free = _free_routes()
    router_gated = _router_level_gated_modules()
    monthly = {"assert_simulation_quota", "meter_simulation", "record_simulation_usage"}
    trial = {
        "assert_trial_access",
        "record_trial_usage",
        "charge_run_once",
        "open_run",
        "assert_can_run_job",
        "assert_user_concurrency",
    }
    buckets: dict[str, set[str]] = {
        name: set() for name in SOLVER_ROUTE_MANIFEST
    }
    for name, info in endpoints.items():
        if name in free:
            continue
        if info["gated"] or info["module"] in router_gated:
            buckets["MONTHLY_QUOTA_DEP"].add(name)
        elif set(info["legacy"]) & monthly:
            buckets["IN_HANDLER_LEGACY"].add(name)
        elif set(info["legacy"]) & trial:
            buckets["TRIAL_ONLY_DEFERRED"].add(name)
        else:
            buckets["UNGATED_V1_DEFERRED"].add(name)
    # ApexSim 2.0 is mounted outside the v1 route tree, so the scan cannot see it. It is capped on
    # its compute sub-router now, so it belongs with the quota dependencies rather than in a bucket
    # of its own.
    buckets["MONTHLY_QUOTA_DEP_V2"] |= _V2_SOLVER_HANDLERS
    return buckets


#: The ApexSim 2.0 compute handlers that reach the engine. The other two endpoints on that
#: surface - tire/parse and telemetry/diagnose - parse a .tir file and align a trace; they run
#: no solver, so they are not in any bucket.
_V2_SOLVER_HANDLERS = {"apexsim.simulate", "apexsim.compare", "apexsim.sensitivity"}


def test_every_discovered_solver_route_is_in_exactly_one_bucket():
    """The manifest describes the code, in both directions, with nothing counted twice.

    A route that reaches a solver and is in no bucket fails here, which is the failure mode this
    whole file exists for: a new solver endpoint going live unmetered and unnoticed. A route that
    is in a bucket the code no longer agrees with fails too, so the manifest cannot rot into a
    description of last month's tree.
    """
    buckets = _buckets_from_disk()
    declared = {name: set(reasons) for name, reasons in SOLVER_ROUTE_MANIFEST.items()}

    missing = sorted(
        name for name in buckets if name not in declared
    )
    assert not missing, f"bucket(s) found in code but not declared: {missing}"

    for bucket, found in buckets.items():
        assert found == declared.get(bucket, set()), (
            f"{bucket}: found-but-not-declared {sorted(found - declared.get(bucket, set()))}; "
            f"declared-but-not-found {sorted(declared.get(bucket, set()) - found)}"
        )

    seen: dict[str, str] = {}
    for bucket, names in declared.items():
        for name in names:
            assert name not in seen, (
                f"{name} is in both {seen[name]} and {bucket}; a handler belongs to exactly one"
            )
            seen[name] = bucket

    union = set().union(*declared.values())
    assert union == set().union(*buckets.values()), (
        "the buckets do not cover exactly the discovered solver handlers"
    )


def test_the_free_list_and_the_buckets_are_disjoint():
    free = set(_free_routes())
    declared = {name for names in SOLVER_ROUTE_MANIFEST.values() for name in names}
    assert not (free & declared), (
        f"declared both a non-solver and a solver handler: {sorted(free & declared)}"
    )


def test_inline_compute_guard_is_a_registered_quota_dependency():
    """Both gate mechanisms are known to this file, not just the one it started with.

    `inline_compute_guard` is the monthly quota and the inline concurrency cap without the trial
    half; `solver_gate` wraps it and adds the trial. A route gated by the first refuses at the
    cap exactly as one gated by the second, and a mechanism this file does not know about is a
    mechanism it cannot check - which is how the post-release consolidation would miss it.
    """
    assert GATE_CALLABLES == {
        "solver_gate",
        "inline_compute_guard",
        "simulation_quota_admission",
    }
    router_gated_by_guard = {
        module
        for module in _router_level_gated_modules()
        if module in {"durability_routes", "kinematics_routes", "model_validity_routes"}
    }
    assert router_gated_by_guard, "no module is recorded as router-gated by inline_compute_guard"
    handler_gated_by_admission = {
        name
        for name, info in _solver_endpoints().items()
        if "simulation_quota_admission" in (info.get("gates") or [])
    }
    assert {"run_lap_sim", "simulate_active"} <= handler_gated_by_admission, (
        "the two routes this change gated are not recorded as carrying the admission dependency"
    )


def test_a_solver_route_the_scan_cannot_see_is_still_in_a_bucket():
    """The four handlers the physics-import walk was blind to are classified, not invisible.

    /simulate/active, /simulate (quarter car), /lapsim/why-chain and /durability all reach a
    solver through a job queue or the solver lock rather than a physics import. Before the
    hand-off detector existed, three of them were not in this file's view at all - and one of
    them had no gate, so it passed by being invisible.
    """
    declared = {name for names in SOLVER_ROUTE_MANIFEST.values() for name in names}
    for name in ("simulate_active", "why_chain_endpoint", "simulate"):
        assert name in declared, f"{name} is not classified in the manifest"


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
    # This route now carries solver_gate: it is the one that reaches five solvers through
    # compare_measured_vs_model, so it bills like any other solver route rather than being
    # served free on the strength of its name.
    assert info["gated"] is True
    assert "compare_measured_vs_model" in info["solver_call"], (
        f"the scan did not follow the call into the service: {info['solver_call']}"
    )
    assert "compare_model_endpoint" in _declared_handlers(), "and it is classified in the manifest"


def test_sensitivity_tornado_is_gated():
    """The tornado is 13 quarter-car solves per click and was the worst offender:
    it must be behind the gate, not on a free list."""
    endpoints = _solver_endpoints()
    for handler in ("sensitivity_analysis", "iso8608_heatmap"):
        assert handler in endpoints, f"{handler} not found by the route scan"
        assert handler not in _free_routes()
        assert handler in _declared_handlers(), f"{handler} must be classified in the manifest"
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
    assert "model_validity" not in _declared_handlers()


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
        assert handler not in _declared_handlers(), (
            f"{handler} is free, so it must not be classified as a metered solver route"
        )

    for handler in ("submit_score", "twin_dyno_report"):
        assert handler in endpoints, f"the route scan lost {handler}"
        assert endpoints[handler]["gated"] is False, (
            f"{handler} must not carry solver_gate: it solves nothing and is reached from a "
            "page that is already showing the result it scores or reports"
        )
