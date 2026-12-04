"""
backend/api/route_cache.py
==========================
In-process result cache for the synchronous, pure solve routes.

Why this exists
---------------
The steady-state handling endpoints (``/api/v1/handling/diagram`` and
``/api/v1/handling/compare``) are deterministic: the same request payload always
produces the same physics.  A page that re-renders, a user who presses the same
button twice, and two users looking at the same reference setup all pay for the
same O(n) diagram sweep again.  On Vercel each of those costs Fluid Active CPU,
which is the metered resource.

Where this lives, and where it must not
---------------------------------------
This module is a *route layer* concern only.  It wraps the route handler around
the physics call; it never reaches inside a frozen physics file, never changes a
solver, and never changes a number.  A cache hit returns the body the computing
request produced, byte for byte, including that run's ``handling_run_id`` and
``provenance.timestamp``, because it *is* that run.  Nothing is recomputed and
nothing is re-stamped.

Safety properties
-----------------
* Disabled by default?  No - enabled, but with a kill switch
  (``SUSPENSIONLAB_ROUTE_CACHE=0``) and a short TTL (``SUSPENSIONLAB_ROUTE_CACHE_TTL_S``,
  default 300 s) so a stale entry cannot outlive a deploy for long.
* Keyed on the request payload only.  No user id, plan or session goes into the
  key, and nothing user-specific is stored in the value: the solve routes this
  wraps are pure functions of the payload.
* Bounded: at most ``SUSPENSIONLAB_ROUTE_CACHE_MAX_ENTRIES`` entries (default 256),
  least-recently-used evicted first, so a long-lived instance cannot grow without
  limit.
* Failures are never cached.  Only a successfully computed body is stored.
* Trial / quota accounting stays *outside* the cache, in the route, so a cache
  hit still consumes the trial unit it would have consumed while computing.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, Optional, Tuple

from suspensionlab.backend.services.build_id import resolve_build_id

__all__ = [
    "RouteCache",
    "cache_key",
    "canonical_json",
    "normalize_payload",
    "release_fingerprint",
    "route_cache_enabled",
]

#: Significant digits kept when hashing floats.  12 is above the precision of every solver
#: input in this codebase and well below the 15-17 digits where a float's last bits are noise,
#: so two requests that mean the same number land on the same key while a genuinely different
#: input (0.3 vs 0.31) still misses.
FLOAT_SIG_DIGITS = 12

_DISABLED_VALUES = {"0", "false", "False", "no", "off", ""}


def route_cache_enabled() -> bool:
    """Global kill switch, read per call so it can be flipped without a restart."""
    raw = os.environ.get("SUSPENSIONLAB_ROUTE_CACHE", "1")
    return raw not in _DISABLED_VALUES


def release_fingerprint() -> str:
    """Identifies the code that computed an entry, so a deploy cannot serve an old solve.

    Uses the same build identity the reports use (``resolve_build_id``), which reads the commit
    injected by CI/Vercel.  Locally that is the literal "UNSET", which is fine: a local process
    does not outlive its own code.
    """
    return resolve_build_id()


def normalize_payload(obj: Any) -> Any:
    """Round floats to ``FLOAT_SIG_DIGITS`` and make the structure JSON-shaped."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        if obj != obj or obj in (float("inf"), float("-inf")):
            return repr(obj)
        return float(f"{obj:.{FLOAT_SIG_DIGITS}g}")
    if isinstance(obj, dict):
        return {str(k): normalize_payload(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [normalize_payload(v) for v in obj]
    return obj


def canonical_json(payload: Any) -> str:
    """Order-independent, float-stable JSON for hashing.

    ``sort_keys`` makes ``{"a":1,"b":2}`` and ``{"b":2,"a":1}`` the same key, which
    is what a caller means by "the same request".  ``default=str`` keeps an
    unexpected non-JSON type (a numpy scalar that slipped into a params dict, say)
    from turning into a cache miss with an exception attached.
    """
    return json.dumps(
        normalize_payload(payload), sort_keys=True, separators=(",", ":"), default=str
    )


def cache_key(route: str, payload: Any) -> str:
    """Stable key for one (route, payload) pair, scoped to the running release."""
    material = json.dumps(
        {"route": route, "release": release_fingerprint(), "body": canonical_json(payload)},
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"{route}:{digest}"


class RouteCache:
    """A tiny bounded TTL cache.  One instance per route family."""

    def __init__(
        self,
        ttl_s: Optional[float] = None,
        max_entries: Optional[int] = None,
        enabled: Optional[Callable[[], bool]] = None,
    ) -> None:
        self._ttl_s = ttl_s
        self._max_entries = max_entries
        self._enabled = enabled or route_cache_enabled
        self._data: "OrderedDict[str, Tuple[float, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.computes = 0

    # -- configuration (env read lazily so tests and ops can override) --------
    @property
    def ttl_s(self) -> float:
        if self._ttl_s is not None:
            return self._ttl_s
        return float(os.environ.get("SUSPENSIONLAB_ROUTE_CACHE_TTL_S", "300"))

    @property
    def max_entries(self) -> int:
        if self._max_entries is not None:
            return self._max_entries
        return int(os.environ.get("SUSPENSIONLAB_ROUTE_CACHE_MAX_ENTRIES", "256"))

    # -- core ----------------------------------------------------------------
    def get(self, key: str) -> Optional[Any]:
        if not self._enabled():
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                self.misses += 1
                return None
            stored_at, value = entry
            if now - stored_at > self.ttl_s:
                del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            # Deep copy: a caller that mutates the returned body must not corrupt the entry.
            return copy.deepcopy(value)

    def put(self, key: str, value: Any) -> None:
        if not self._enabled():
            return
        now = time.monotonic()
        with self._lock:
            # Deep copy on the way in as well as out: the caller that triggered the compute
            # keeps its own object and cannot mutate the stored entry.
            self._data[key] = (now, copy.deepcopy(value))
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)
                self.evictions += 1

    def get_or_compute(self, key: str, compute: Callable[[], Any]) -> Tuple[Any, bool]:
        """Return ``(value, served_from_cache)``.  Exceptions propagate and are not cached."""
        cached = self.get(key)
        if cached is not None:
            return cached, True
        value = compute()
        self.computes += 1
        self.put(key, value)
        return value, False

    def record_compute(self) -> None:
        """Count a solve this cache paid for (the route calls this after a successful compute)."""
        with self._lock:
            self.computes += 1

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "entries": len(self._data),
                "hits": self.hits,
                "misses": self.misses,
                "computes": self.computes,
                "evictions": self.evictions,
                "ttl_s": self.ttl_s,
                "max_entries": self.max_entries,
                "enabled": self._enabled(),
            }
