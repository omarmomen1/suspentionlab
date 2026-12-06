"""Compile the full-car numba kernels once, at image build time.

``full_car.py`` marks six hot functions ``@njit(cache=True)``. The compiled
kernels are cached on disk under ``NUMBA_CACHE_DIR``, which in the container is
a path that is recreated with every instance, so without this step every fresh
container recompiles all six inside the first customer's solve.

Measured on the Render production build on 2026-12-06: the first solve on a
freshly started API process took about 24 s with charts drawn at about 33 s,
the second solve on the same process about 2 s with charts at about 4 s.

Running this module during the image build leaves the compiled kernels inside
the image, so a cold instance loads them instead of compiling them. The module
fails loudly if any kernel was not compiled, so a partial warmup cannot ship.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from numba import config as numba_config

from suspensionlab.physics import full_car
from suspensionlab.physics.full_car import (
    FourCornerRoadProfile,
    FullCarParams,
    run_full_car_analysis,
)

# Every @njit(cache=True) function in full_car.py, in source order.
KERNELS = (
    "_get_damper_fast",
    "_get_bump_fast",
    "_get_tire_force_inner",
    "_get_tire_force",
    "_compute_full_car_forces_fast",
    "_full_car_ode_fast",
)


def _params() -> FullCarParams:
    """A class-typical car; the values do not matter, only the types do."""
    return FullCarParams(
        m_s=1200.0,
        I_x=500.0,
        I_y=1800.0,
        m_uf=80.0,
        m_ur=80.0,
        k_sf=25000.0,
        k_sr=25000.0,
        c_f=2050.0,
        c_r=2050.0,
        k_arb_f=20000.0,
        k_arb_r=10000.0,
        k_tf=200000.0,
        k_tr=200000.0,
        L=2.65,
        a=1.2,
        b=1.45,
        tw_f=1.6,
        tw_r=1.6,
        speed_mps=27.8,
        cg_height_mm=420.0,
    )


def _profile() -> FourCornerRoadProfile:
    """A short step input; long enough for the solver to exercise every kernel."""
    time = np.arange(0.0, 2.0, 0.002)
    left = np.where(time >= 0.5, 0.02, 0.0)
    return FourCornerRoadProfile(
        time=time,
        z_rfl=left,
        z_rfr=left * 0.3,
        z_rrl=np.roll(left, 40),
        z_rrr=np.roll(left, 40) * 0.3,
    )


def cached_kernels() -> set[str]:
    """Which of the six kernels have a compiled cache index on disk.

    Five of the six are only ever called from inside another numba function, so
    numba compiles them as part of their caller and their dispatcher's
    ``signatures`` stay empty. The artifact that matters - and the one the image
    ships - is the cache index file, so check for that instead.
    """
    root = Path(numba_config.CACHE_DIR)
    found: set[str] = set()
    for index in root.rglob("full_car.*.nbi"):
        # "full_car._get_bump_fast-255.py310.nbi" -> "_get_bump_fast"
        parts = index.name.split(".")
        if len(parts) < 4 or parts[0] != "full_car":
            continue
        found.add(parts[1].rsplit("-", 1)[0])
    return found


def warm() -> tuple[str, ...]:
    """Run one solve, then fail if any of the six kernels was not compiled."""
    run_full_car_analysis(_params(), _profile())
    missing = [name for name in KERNELS if name not in cached_kernels()]
    if missing:
        raise SystemExit(
            "numba warmup left kernels uncompiled (no cache index for: "
            + ", ".join(missing)
            + ")"
        )
    return KERNELS


def main() -> int:
    names = warm()
    print(
        "warmed %d numba kernels: %s" % (len(names), ", ".join(names)),
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
