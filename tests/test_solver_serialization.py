"""
tests/test_solver_serialization.py
==================================
scipy's LSODA is not reentrant, and nothing in the app serialized it.

Concurrent quarter-car solves corrupt each other's Fortran state and come back
NaN — no exception, no warning, just NaN in the metrics. On master, in one
process:

  * 8 concurrent quarter-car solves -> 7 NaN, 1 correct;
  * /sensitivity, whose 13 perturbation solves run concurrently, returned NaN
    for every parameter's magnitude, so the Setup Sensitivity tornado chart is
    NaN in production.

These tests fail on master and pass with the process-wide solver lock. The lock
lives in backend code (backend/core/solver_lock.py) because quarter_car.py,
half_car.py and full_car.py are hash-certified frozen files.
"""
import asyncio
import math
import threading
import time

import numpy as np
import pytest

import suspensionlab.backend.api.routes.sensitivity as sensitivity_route
from suspensionlab.backend.core.compute_governance import bounded_run
from suspensionlab.physics.quarter_car import (
    QuarterCarParams,
    RoadProfile,
    run_quarter_car_analysis,
)
from suspensionlab.shared.models import (
    QuarterCarParamsSchema,
    RoadProfileSchema,
    SimulateRequest,
)


def _params() -> QuarterCarParams:
    return QuarterCarParams()


def _profile() -> RoadProfile:
    # Short run: these tests are about concurrency, not about the physics.
    return RoadProfile(profile_type="step", amplitude=0.05, duration=1.0)


def _reference() -> float:
    value = run_quarter_car_analysis(_params(), _profile()).rms_body_accel_wk
    assert math.isfinite(value) and value > 0.0, value
    return value


# ── 1. Concurrent solves return the sequential answer ────────────────────────


@pytest.mark.asyncio
async def test_concurrent_quarter_car_solves_match_the_sequential_value():
    """Four overlapping solves must each return the single-solve number, not NaN."""
    reference = _reference()

    results = await asyncio.gather(
        *[
            bounded_run(
                run_quarter_car_analysis, _params(), _profile(), timeout=120.0, model="quarter_car"
            )
            for _ in range(4)
        ]
    )
    got = [r.rms_body_accel_wk for r in results]

    assert all(math.isfinite(v) for v in got), f"NaN from a concurrent solve: {got}"
    assert got == [reference] * 4, (got, reference)


@pytest.mark.asyncio
async def test_worker_solve_helper_matches_the_sequential_value():
    """The job path (unified_worker) takes the same lock."""
    from suspensionlab.backend.workers.unified_worker import _solve_in_thread

    reference = _reference()

    results = await asyncio.gather(
        *[_solve_in_thread(run_quarter_car_analysis, _params(), _profile()) for _ in range(3)]
    )
    got = [r.rms_body_accel_wk for r in results]

    assert all(math.isfinite(v) for v in got), f"NaN from a concurrent solve: {got}"
    assert got == [reference] * 3, (got, reference)


# ── 2. The lock is real, and only where it is needed ─────────────────────────


@pytest.mark.asyncio
async def test_bounded_run_serializes_solver_families_and_leaves_others_parallel():
    """Solver families run one at a time; an unrelated call still overlaps."""
    from suspensionlab.backend.core.solver_lock import is_serialized

    for model in ("quarter_car", "half_car", "full_car", "active_quarter_car", "durability"):
        assert is_serialized(model), model
    for model in (None, "kinematics", "lap_sim"):
        assert not is_serialized(model), model

    def make_work():
        state = {"active": 0, "peak": 0}
        guard = threading.Lock()

        def work():
            with guard:
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
            time.sleep(0.15)
            with guard:
                state["active"] -= 1
            return 1

        return state, work

    serialized_state, serialized_work = make_work()
    await asyncio.gather(
        *[bounded_run(serialized_work, timeout=60.0, model="quarter_car") for _ in range(4)]
    )
    assert serialized_state["peak"] == 1, serialized_state

    # Same work without a solver family: the pool really does overlap, so the
    # assertion above is not vacuous on this machine.
    plain_state, plain_work = make_work()
    await asyncio.gather(*[bounded_run(plain_work, timeout=60.0) for _ in range(4)])
    assert plain_state["peak"] > 1, plain_state


def test_solver_lock_is_process_wide_and_reentrant():
    from suspensionlab.backend.core.solver_lock import run_locked, solver_lock

    assert solver_lock() is solver_lock()
    # A solve that calls another solve on the same thread must not deadlock.
    assert run_locked(lambda: run_locked(lambda: 42)) == 42


# ── 3. The route that was NaN in production ─────────────────────────────────


@pytest.mark.skipif(
    not hasattr(asyncio, "TaskGroup"),
    reason="the route uses asyncio.TaskGroup, which is Python 3.11+ (CI runs 3.11)",
)
@pytest.mark.asyncio
async def test_sensitivity_route_returns_real_magnitudes():
    """/sensitivity ran 13 solves concurrently and reported NaN for all six params."""
    req = SimulateRequest(params=QuarterCarParamsSchema(), profile=RoadProfileSchema())

    out = await sensitivity_route.sensitivity_analysis(req)
    magnitudes = {s["param_key"]: s["magnitude"] for s in out["sensitivities"]}

    assert magnitudes, out
    assert all(math.isfinite(v) for v in magnitudes.values()), f"NaN magnitude: {magnitudes}"
    assert all(v > 0.0 for v in magnitudes.values()), magnitudes

    # One parameter recomputed one solve at a time must match the route exactly.
    base_params = req.params.model_dump()
    profile = req.profile.model_dump()
    base = await sensitivity_route._run_one(base_params, profile)
    high = await sensitivity_route._run_one(
        sensitivity_route._perturb_params(base_params, "m_s", +sensitivity_route.DELTA), profile
    )
    low = await sensitivity_route._run_one(
        sensitivity_route._perturb_params(base_params, "m_s", -sensitivity_route.DELTA), profile
    )
    deltas = [
        (high[kpi] - low[kpi]) / (2.0 * sensitivity_route.DELTA * base[kpi]) for kpi in base
    ]
    expected = float(np.sqrt(np.mean([d**2 for d in deltas])))

    assert magnitudes["m_s"] == pytest.approx(expected, rel=1e-12), (magnitudes["m_s"], expected)
