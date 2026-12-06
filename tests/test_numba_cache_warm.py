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


# A solve that must complete whatever happens to the numba cache directory.
_SOLVE_SCRIPT = '''
import numpy as np
from suspensionlab.physics.full_car import (
    FourCornerRoadProfile, FullCarParams, run_full_car_analysis,
)
p = FullCarParams(
    m_s=1200.0, I_x=500.0, I_y=1800.0, m_uf=80.0, m_ur=80.0,
    k_sf=25000.0, k_sr=25000.0, c_f=2050.0, c_r=2050.0,
    k_arb_f=20000.0, k_arb_r=10000.0, k_tf=200000.0, k_tr=200000.0,
    L=2.65, a=1.2, b=1.45, tw_f=1.6, tw_r=1.6, speed_mps=27.8, cg_height_mm=420.0,
)
t = np.arange(0.0, 2.0, 0.002)
z = np.where(t >= 0.5, 0.02, 0.0)
prof = FourCornerRoadProfile(
    time=t, z_rfl=z, z_rfr=z * 0.3, z_rrl=np.roll(z, 40), z_rrr=np.roll(z, 40) * 0.3,
)
result = run_full_car_analysis(p, prof)
print("SOLVE_OK", type(result).__name__)
'''


def _run_solve(workdir: Path, cache_dir: str) -> subprocess.CompletedProcess:
    script = workdir / "solve_only.py"
    script.write_text(_SOLVE_SCRIPT)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)])
    env["NUMBA_CACHE_DIR"] = cache_dir
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=str(workdir),
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )


def test_a_cache_directory_that_cannot_be_used_does_not_stop_the_solve():
    """The cache is an optimisation: an unusable directory must cost time, not the request.

    The image bakes the cache, but the deployment must survive the cache being
    missing, unreadable or unwritable - a slow first solve is acceptable, a dead
    service is not. /proc rejects a new directory for any user, including root,
    so this case exercises the fallback everywhere.
    """
    with tempfile.TemporaryDirectory() as tmp:
        run = _run_solve(Path(tmp), "/proc/suspensionlab-numba-cache-does-not-exist")

    assert run.returncode == 0, (
        "the solve failed instead of falling back when the numba cache directory "
        "could not be created:\n" + run.stdout[-2000:] + run.stderr[-2000:]
    )
    assert "SOLVE_OK" in run.stdout, run.stdout[-2000:]


def test_a_cache_directory_without_read_permission_does_not_stop_the_solve():
    """Same guarantee for a directory that exists but cannot be read."""
    if os.geteuid() == 0:
        import pytest

        pytest.skip("running as root: a 000 directory is still readable")
    with tempfile.TemporaryDirectory() as tmp:
        blocked = Path(tmp) / "blocked"
        blocked.mkdir()
        blocked.chmod(0o000)
        try:
            run = _run_solve(Path(tmp), str(blocked))
        finally:
            blocked.chmod(0o700)

    assert run.returncode == 0, (
        "the solve failed instead of falling back when the numba cache directory "
        "was unreadable:\n" + run.stdout[-2000:] + run.stderr[-2000:]
    )
    assert "SOLVE_OK" in run.stdout, run.stdout[-2000:]
