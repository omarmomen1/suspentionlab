"""The build-time cache assertion must reject a host that does not share the bake's key.

Numba's cache key carries the target CPU name and feature string, so a cache
baked on one host is invisible to a process reporting different ones. The image
pins NUMBA_CPU_NAME and NUMBA_CPU_FEATURES in both stages for that reason, and
scripts/verify_numba_cache_hit.py is the build-time assertion that catches it if
the pin ever goes missing. These tests prove the assertion both ways: it passes
for the pinned environment it is run under in the image, and it fails for a
different CPU name against the same baked cache.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_numba_cache_hit.py"
MODULE = "suspensionlab.physics.warm_numba_cache"

# The pin the image sets in both stages.
PIN = {"NUMBA_CPU_NAME": "x86-64-v3", "NUMBA_CPU_FEATURES": ""}


def _env(cache_dir: Path, **overrides: str) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)])
    env["NUMBA_CACHE_DIR"] = str(cache_dir)
    env.update(PIN)
    env.update(overrides)
    return env


def _bake(cache_dir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", MODULE],
        cwd=str(ROOT),
        env=_env(cache_dir),
        capture_output=True,
        text=True,
        timeout=900,
    )


def _assert_cache_used(cache_dir: Path, **overrides: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(ROOT),
        env=_env(cache_dir, **overrides),
        capture_output=True,
        text=True,
        timeout=900,
    )


def test_a_cache_baked_with_the_pin_is_used_by_the_pinned_environment(tmp_path):
    cache = tmp_path / "cache"
    bake = _bake(cache)
    assert bake.returncode == 0, bake.stderr[-2000:]
    assert "warmed 6 numba kernels" in bake.stderr, bake.stderr[-2000:]

    run = _assert_cache_used(cache)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    assert "none written" in run.stdout, run.stdout[-2000:]


def test_the_same_cache_is_rejected_for_a_different_cpu_name(tmp_path):
    """The defect this guards: a host with another CPU name recompiles every kernel."""
    cache = tmp_path / "cache"
    bake = _bake(cache)
    assert bake.returncode == 0, bake.stderr[-2000:]

    run = _assert_cache_used(cache, NUMBA_CPU_NAME="generic")
    assert run.returncode == 1, run.stdout[-2000:] + run.stderr[-2000:]
    assert "written instead of loaded" in run.stderr, run.stderr[-2000:]
