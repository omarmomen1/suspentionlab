"""Fail if the baked numba cache is not the cache this host looks up.

Numba keys a cached kernel on the codegen magic tuple, which carries the target
CPU name and feature string (numba/core/codegen.py: magic_tuple), on top of the
function's signature and bytecode. A cache baked on the build host is therefore
invisible to a runtime host that reports a different CPU name or feature string:
the index still loads, no entry matches, and every kernel is compiled again
inside the first customer's solve. Pinning NUMBA_CPU_NAME and NUMBA_CPU_FEATURES
to the same values in both image stages makes that key host independent.

Run this in the runtime stage with the pinned environment. A build whose cache
cannot be used fails here instead of costing a customer the compile.

Exit 0 when the solve loaded every kernel from the baked cache, 1 when it did
not, with the reason printed.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# The production path: what routes/simulate/full_car.py calls for a real request.
SOLVE = """
import numpy as np
from suspensionlab.physics.full_car import FourCornerRoadProfile, FullCarParams
from suspensionlab.physics.trace_pipelines import run_full_car_analysis_hd

p = FullCarParams(
    m_s=1200.0, I_x=500.0, I_y=1800.0, m_uf=80.0, m_ur=80.0,
    k_sf=25000.0, k_sr=25000.0, c_f=2050.0, c_r=2050.0,
    k_arb_f=20000.0, k_arb_r=10000.0, k_tf=200000.0, k_tr=200000.0,
    L=2.65, a=1.2, b=1.45, tw_f=1.6, tw_r=1.6, speed_mps=27.8,
    cg_height_mm=420.0,
)
t = np.arange(0.0, 2.0, 0.002)
z = np.where(t >= 0.5, 0.02, 0.0)
prof = FourCornerRoadProfile(
    time=t, z_rfl=z, z_rfr=z * 0.3, z_rrl=np.roll(z, 40), z_rrr=np.roll(z, 40) * 0.3,
)
run_full_car_analysis_hd(p, prof)
print("SOLVE_OK")
"""


def cache_files(root: Path) -> set[Path]:
    if not root.is_dir():
        return set()
    return {p for p in root.rglob("*") if p.suffix in {".nbi", ".nbc"}}


def main() -> int:
    raw = os.environ.get("NUMBA_CACHE_DIR", "")
    if not raw:
        print("NUMBA_CACHE_DIR is not set: nothing to verify", file=sys.stderr)
        return 1
    root = Path(raw)

    before = cache_files(root)
    if not before:
        print(
            "no baked numba cache under %s: the build-time warmup did not run or "
            "wrote somewhere else" % root,
            file=sys.stderr,
        )
        return 1

    env = dict(os.environ, NUMBA_DEBUG_CACHE="1")
    proc = subprocess.run(
        [sys.executable, "-c", SOLVE], env=env, capture_output=True, text=True
    )
    output = proc.stdout + proc.stderr
    if proc.returncode != 0 or "SOLVE_OK" not in proc.stdout:
        print("the solve failed, so the cache was never exercised:\n" + output[-3000:],
              file=sys.stderr)
        return 1

    lines = [line for line in output.splitlines() if line.startswith("[cache]")]
    saved = [line for line in lines if " saved " in line]
    loaded = [line for line in lines if " loaded " in line]
    appeared = cache_files(root) - before

    problems = []
    if saved:
        problems.append(
            "%d cache entries were written instead of loaded, so this host does not "
            "share the baked cache key (first: %s)" % (len(saved), saved[0])
        )
    if appeared:
        problems.append("%d new cache files appeared under %s" % (len(appeared), root))
    if not loaded:
        problems.append("the solve never consulted the baked cache")

    if problems:
        print("the baked numba cache is not usable here:", file=sys.stderr)
        for problem in problems:
            print("  - " + problem, file=sys.stderr)
        print(
            "NUMBA_CPU_NAME=%r NUMBA_CPU_FEATURES=%r"
            % (os.environ.get("NUMBA_CPU_NAME"), os.environ.get("NUMBA_CPU_FEATURES")),
            file=sys.stderr,
        )
        return 1

    print(
        "baked numba cache used: %d entries loaded, none written (NUMBA_CPU_NAME=%r, "
        "NUMBA_CPU_FEATURES=%r)"
        % (len(loaded), os.environ.get("NUMBA_CPU_NAME"),
           os.environ.get("NUMBA_CPU_FEATURES"))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
