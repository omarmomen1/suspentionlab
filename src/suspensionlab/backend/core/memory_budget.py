"""
backend/core/memory_budget.py
=============================
SL-OOM: a stated memory budget for in-request compute.

The API runs on a 512 MB instance. When a request allocates more than the
instance has, the kernel does not raise anything the process can catch: it
kills the process. The caller gets a bare 502 with an empty body, and every
other request in flight dies with it. On 2026-12-06 that is exactly what
happened: a default 20x20 /simulate/sweep took the API down for ~70 s
("Instance failed: ran out of memory (used over 512MB)").

A route that loops solver calls therefore measures what it is about to
allocate against this budget *before* it allocates, and refuses with a message
that names the limit and what to reduce. Refusing is the only safe failure: a
MemoryError is not reliably raised before the OOM killer acts, and a timeout
does not help because the process is already gone.

Nothing here is a guess. The numbers come from measuring the real routes
(see SWEEP_CHUNK_COLUMNS in routes/simulate/sweep.py for the sweep figures).
"""
from __future__ import annotations

import os

from fastapi import HTTPException

# The free instance's hard limit. Overridable so a larger plan, or a local run,
# states its own ceiling instead of inheriting this one.
DEFAULT_INSTANCE_MEMORY_MB = 512.0

# Headroom kept back for the response body, the JSON encoder, GC lag and
# whatever else is in flight on the same process. A request that fills the
# instance to the last megabyte still gets killed, so the budget is never the
# whole ceiling.
RESERVE_MB = 96.0


def instance_memory_mb() -> float:
    """The memory ceiling this process is expected to fit inside."""
    raw = (os.getenv("SL_INSTANCE_MEMORY_MB") or "").strip()
    if raw:
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
    return DEFAULT_INSTANCE_MEMORY_MB


def current_rss_mb() -> float:
    """Resident set size of this process, in MB.

    /proc/self/statm field 2 is the resident page count, which reflects what the
    instance is actually charged for. ru_maxrss is the high-water mark and would
    never come back down after one large request, so it is only the fallback.
    """
    try:
        with open("/proc/self/statm", "r", encoding="ascii") as fh:
            resident_pages = int(fh.read().split()[1])
        return resident_pages * os.sysconf("SC_PAGE_SIZE") / (1024.0 * 1024.0)
    except Exception:
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def available_compute_mb(reserve_mb: float = RESERVE_MB) -> float:
    """MB this request may allocate right now, after the reserve."""
    return max(0.0, instance_memory_mb() - current_rss_mb() - reserve_mb)


def require_compute_mb(needed_mb: float, *, what: str, reduce_hint: str) -> None:
    """Refuse a request that would not fit, instead of letting it kill the process.

    Raises 413 with a message that states the ceiling, what is free and what to
    reduce. Nothing is allocated and nothing is written when this raises.
    """
    available = available_compute_mb()
    if needed_mb <= available:
        return
    instance = instance_memory_mb()
    raise HTTPException(
        status_code=413,
        detail=(
            f"This request would need about {needed_mb:.0f} MB of working memory, but the API "
            f"instance has {instance:.0f} MB in total and about {available:.0f} MB free "
            f"({RESERVE_MB:.0f} MB is always kept back). Nothing was run. "
            f"Reduce {what}: {reduce_hint}."
        ),
    )
