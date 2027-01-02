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

The ceiling is the container's own cgroup limit, read at call time. The 512 MB
figure is only the fallback for a process that states no limit: a guard that
hardcoded 512 MB was measuring the pytest runner's resident set in CI and
refused a 0.55 MB sweep with "about 0 MB free" (2026-12-06). The limit has to
come from what the process is actually allowed, not from a constant.
"""
from __future__ import annotations

import logging
import os

from fastapi import HTTPException

logger = logging.getLogger(__name__)

# Set once, so the budget line is logged per process and not per request.
_logged_budget = False

# Resident size when this process first asked about its budget, captured lazily.
_baseline_rss_mb: float | None = None

# The free instance's hard limit. Used only when the container states no limit
# of its own. Overridable so a larger plan, or a local run, names its ceiling.
DEFAULT_INSTANCE_MEMORY_MB = 512.0

# Where a container publishes its memory ceiling: cgroup v2 first, then v1.
# Read per call, never cached: these files are per-container.
CGROUP_LIMIT_FILES = (
    "/sys/fs/cgroup/memory.max",
    "/sys/fs/cgroup/memory/memory.limit_in_bytes",
)

# Both cgroup spellings of "no limit". A process with no ceiling needs no
# budget, and inventing one for it is what refused a 0.55 MB request on CI.
NO_LIMIT = float("inf")

# Where the ceiling came from, so a refusal can say it out loud.
LIMIT_FROM_ENV = "from SL_INSTANCE_MEMORY_MB"
LIMIT_FROM_CGROUP = "read from the container's cgroup limit"
LIMIT_ASSUMED = "assumed, because no container limit was readable"

# Headroom kept back for the response body, the JSON encoder, GC lag and
# whatever else is in flight on the same process. A request that fills the
# instance to the last megabyte still gets killed, so the budget is never the
# whole ceiling.
RESERVE_MB = 96.0


def _limit_from_file(path: str) -> float | None:
    """The ceiling one cgroup limit file states, in MB. None: this file says nothing."""
    try:
        with open(path, "r", encoding="ascii") as fh:
            raw = fh.read().strip()
    except OSError:
        return None
    if raw == "max":
        # cgroup v2 spells "no limit" as the literal string `max`.
        return NO_LIMIT
    if not raw:
        return None
    try:
        limit_bytes = int(raw)
    except ValueError:
        return None
    if limit_bytes <= 0:
        return None
    limit_mb = limit_bytes / (1024.0 * 1024.0)
    # cgroup v1 reports "no limit" as a page-rounded ~9.2e18 bytes, not a word.
    return NO_LIMIT if limit_mb >= 1e9 else limit_mb


def cgroup_limit_mb(files: tuple[str, ...] | None = None) -> float | None:
    """The container's memory ceiling in MB, or None when nothing states one."""
    for path in (CGROUP_LIMIT_FILES if files is None else files):
        limit = _limit_from_file(path)
        if limit is not None:
            return limit
    return None


def memory_limit() -> tuple[float, str]:
    """The memory ceiling in MB, and where that number came from.

    An explicit `SL_INSTANCE_MEMORY_MB` wins. Otherwise the container's cgroup
    limit is the ceiling: that is the number the OOM killer enforces, so it is
    right on a 512 MB Render instance and right on a machine that is not a
    512 MB instance at all. When nothing states a limit the 512 MB figure is an
    assumption, and the source says so — the refusal message prints it, and
    `available_compute_mb()` does not trust an assumption the process itself
    contradicts.
    """
    raw = (os.getenv("SL_INSTANCE_MEMORY_MB") or "").strip()
    if raw:
        try:
            value = float(raw)
            if value > 0:
                return value, LIMIT_FROM_ENV
        except ValueError:
            pass
    limit = cgroup_limit_mb()
    if limit is not None:
        return limit, LIMIT_FROM_CGROUP
    return DEFAULT_INSTANCE_MEMORY_MB, LIMIT_ASSUMED


def instance_memory_mb() -> float:
    """The memory ceiling this process is expected to fit inside."""
    return memory_limit()[0]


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


def baseline_rss_mb() -> float:
    """Resident size of this process the first time it needed a budget.

    Captured once, lazily, before the request that asks. A process's own
    starting footprint says nothing about the instance it is on: a pytest
    runner is already holding hundreds of megabytes when it runs its first
    sweep, and charging that footprint against an assumed ceiling refused a
    0.55 MB request with "about 0 MB free". Growth after this point is what a
    request is charged for when the ceiling is only assumed.
    """
    global _baseline_rss_mb
    if _baseline_rss_mb is None:
        _baseline_rss_mb = current_rss_mb()
    return _baseline_rss_mb


def available_compute_mb(reserve_mb: float = RESERVE_MB) -> float:
    """MB this request may allocate right now, after the reserve.

    NO_LIMIT when the process has no ceiling: nothing to measure against, and a
    refusal there would be about a limit that does not exist.

    When the ceiling was READ (env or cgroup) the budget is what is actually
    free: ceiling minus resident minus reserve. That is the whole process's
    usage and it is right to charge all of it.

    When the ceiling is only ASSUMED, the resident size is measured against the
    process's own baseline instead: ceiling minus reserve minus growth since
    that baseline. The assumption cannot tell "this instance is full" apart
    from "this is not that instance", and the starting footprint is exactly the
    part that cannot be attributed to any request. Real growth still is: a
    process that started at 100 MB and now holds 520 MB has 0 MB left, and is
    refused, while a runner that was already at 600 MB when it first asked is
    admitted for a 0.55 MB sweep.
    """
    total, source = memory_limit()
    if total == NO_LIMIT:
        return NO_LIMIT
    used = current_rss_mb()
    if source == LIMIT_ASSUMED:
        grown = max(0.0, used - baseline_rss_mb())
        return max(0.0, total - reserve_mb - grown)
    return max(0.0, total - used - reserve_mb)


def memory_snapshot() -> dict:
    """What the guard sees right now: ceiling, where it came from, resident and free.

    Published by /health so "can this instance do X" is a curl rather than an
    argument. Four numbers and their provenance, nothing else.
    """
    total, source = memory_limit()
    free = available_compute_mb()
    return {
        "ceiling_mb": None if total == NO_LIMIT else round(total, 1),
        "limit_source": source,
        "resident_mb": round(current_rss_mb(), 1),
        "free_mb": None if free == NO_LIMIT else round(free, 1),
        "reserve_mb": RESERVE_MB,
    }


def require_compute_mb(needed_mb: float, *, what: str, reduce_hint: str) -> None:
    """Refuse a request that would not fit, instead of letting it kill the process.

    Raises 413 with a message that states the ceiling, where that ceiling came
    from, what is free and what to reduce. Nothing is allocated and nothing is
    written when this raises.
    """
    global _logged_budget
    available = available_compute_mb()
    total, source = memory_limit()
    if not _logged_budget:
        # One line per process, so a log says which ceiling the guard used even
        # when nothing was refused. This is how CI answered "which limit did
        # you read" without a request having to fail first.
        _logged_budget = True
        logger.info(
            "compute budget: ceiling %s MB (%s), resident %.0f MB, baseline %.0f MB, "
            "available %s MB, largest request so far %.2f MB",
            "unlimited" if total == NO_LIMIT else f"{total:.0f}",
            source,
            current_rss_mb(),
            baseline_rss_mb(),
            "unlimited" if available == NO_LIMIT else f"{available:.0f}",
            needed_mb,
        )
    if needed_mb <= available:
        return
    # The baseline is only part of the arithmetic when the ceiling was assumed: it is what
    # "growth since this process started asking" is measured against. When the ceiling is read
    # from the container it plays no part, and printing it beside a resident figure that equals
    # it (both are read in the same breath) tells the reader "no growth since boot", which the
    # code never claimed. State only what was measured.
    measured = f"{current_rss_mb():.0f} MB resident"
    if source == LIMIT_ASSUMED:
        measured += f" against a {baseline_rss_mb():.0f} MB baseline"
    raise HTTPException(
        status_code=413,
        detail=(
            f"This request would need about {needed_mb:.0f} MB of working memory, but the API "
            f"instance has {total:.0f} MB in total ({source}), {measured}, and about "
            f"{available:.0f} MB free ({RESERVE_MB:.0f} MB is always kept back). Nothing was run. "
            f"Reduce {what}: {reduce_hint}."
        ),
    )
