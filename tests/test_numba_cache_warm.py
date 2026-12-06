"""The image must ship compiled numba kernels, so a cold instance does not compile.

The defect: full_car.py compiles six kernels on the first solve of a process,
and the container's NUMBA_CACHE_DIR is recreated with every instance, so the
first customer of every session pays for the compile. Measured on the Render
production build on 2026-12-06: about 24 s for the first solve against about
2 s for the second on the same process.

These tests run the build-time warmup and then a solve in separate processes,
with numba's own cache diagnostics on, so they assert the thing that matters -
no kernel is left to compile - without depending on how fast the machine is.

Two numba facts shape the assertions. Numba writes one cache index per compiled
kernel but only looks one up for a function that Python calls directly; the
other five in full_car.py are compiled as part of their caller, so they have an
index and never a lookup of their own. The observable is therefore the absence
of any "index saved" line on the first solve, plus an index file on disk for
each of the six kernels.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = "suspensionlab.physics.warm_numba_cache"

# Every @njit(cache=True) function in physics/full_car.py.
KERNELS = (
    "_get_damper_fast",
    "_get_bump_fast",
    "_get_tire_force_inner",
    "_get_tire_force",
    "_compute_full_car_forces_fast",
    "_full_car_ode_fast",
)


def _run(cache_dir: str, debug_cache: bool) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)])
    env["NUMBA_CACHE_DIR"] = cache_dir
    env["NUMBA_DEBUG_CACHE"] = "1" if debug_cache else "0"
    return subprocess.run(
        [sys.executable, "-m", MODULE],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )


def test_first_solve_after_the_warmup_compiles_no_kernel():
    """A process that starts with the warmed cache compiles nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        cache_dir = os.path.join(tmp, "numba")
        os.makedirs(cache_dir)

        warm = _run(cache_dir, debug_cache=False)
        assert warm.returncode == 0, (
            "the build-time warmup failed:\n" + warm.stdout[-2000:] + warm.stderr[-2000:]
        )

        solve = _run(cache_dir, debug_cache=True)
        assert solve.returncode == 0, (
            "the first solve after the warmup failed:\n"
            + solve.stdout[-2000:]
            + solve.stderr[-2000:]
        )

    # Numba writes its cache diagnostics to stdout, not stderr.
    lines = [
        line for line in (solve.stdout + solve.stderr).splitlines() if "[cache]" in line
    ]
    assert lines, "numba printed no cache diagnostics; NUMBA_DEBUG_CACHE is not observable"
    compiled = [line for line in lines if "saved" in line]
    assert not compiled, (
        "the first solve compiled numba kernels instead of loading them from the "
        "warmed cache: %s" % compiled[:3]
    )


def test_warmup_leaves_a_cache_index_for_every_kernel():
    """Every one of the six kernels has a compiled index on disk after the warmup."""
    with tempfile.TemporaryDirectory() as tmp:
        cache_dir = os.path.join(tmp, "numba")
        os.makedirs(cache_dir)
        warm = _run(cache_dir, debug_cache=False)
        assert warm.returncode == 0, warm.stdout[-2000:] + warm.stderr[-2000:]
        indexes = [p.name for p in Path(cache_dir).rglob("full_car.*.nbi")]

    assert indexes, "the warmup wrote no cache index at all"
    for name in KERNELS:
        assert [i for i in indexes if i.startswith("full_car.%s-" % name)], (
            "no compiled cache index for %s; the warmup does not touch it. Indexes: %s"
            % (name, indexes)
        )
