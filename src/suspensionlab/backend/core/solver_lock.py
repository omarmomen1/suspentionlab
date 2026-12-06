"""
backend/core/solver_lock.py
===========================
SL-LSODA: one non-reentrant solve at a time, process-wide.

scipy's LSODA is not reentrant. It is what `SolverMode.BALANCED` (the default)
uses for the quarter car, and what `full_car.py`'s `ode` object uses. The
Fortran ODEPACK code keeps its state in module-level SAVE blocks, so two solves
running at the same moment corrupt each other — and nothing raises. The second
solve simply returns NaN, which flows into the metrics and out to the page.

Measured on 2026-12-06, one process, quarter car at default parameters:

  * 8 concurrent solves -> 7 NaN, 1 correct (2.0301)
  * 64 concurrent solves -> 63 NaN
  * the same cells one at a time -> all correct (A@10 km/h 0.1035 ...
    H@130 km/h 19.7808 m/s2)
  * /sensitivity, which runs its 13 perturbation solves concurrently, returned
    NaN for every parameter's magnitude on master.

The fix cannot live in the physics modules: quarter_car.py, half_car.py and
full_car.py are hash-certified frozen files. So the serialization lives here,
in backend code, and every path that runs one of these solves in a thread takes
this lock.

Scope: per process. Two processes (two Render instances, or a worker container
beside the API) share neither this lock nor the Fortran state, so per process is
the right scope.

Cost: solves that used to overlap now queue behind each other. A quarter-car
analysis takes ~2 s, so /sensitivity (13 solves) goes from "all at once, NaN" to
~26 s of real numbers, and a second request that needs the solver waits for the
first. Throughput is the price of numbers that are not NaN.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

# Model families whose solvers use a non-reentrant integrator (LSODA), as
# passed to `bounded_run(model=...)`.
NON_REENTRANT_MODEL_FAMILIES = frozenset(
    {
        "quarter_car",
        "half_car",
        "full_car",
        "active_quarter_car",
        "durability",
    }
)

# RLock, not Lock: a solve that itself calls another solve on the same thread
# must not deadlock against its own lock.
_SOLVER_LOCK = threading.RLock()


def solver_lock() -> threading.RLock:
    """The one lock every non-reentrant solve is serialized on."""
    return _SOLVER_LOCK


def run_locked(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run `fn` while holding the process-wide solver lock."""
    with _SOLVER_LOCK:
        return fn(*args, **kwargs)


def is_serialized(model: str | None) -> bool:
    """True when a call tagged with this model family must be serialized."""
    return model is not None and model in NON_REENTRANT_MODEL_FAMILIES
