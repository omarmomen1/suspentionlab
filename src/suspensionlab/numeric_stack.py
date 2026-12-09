"""Which numeric stack produced a number.

A pinned output is only reproducible if the stack that produced it is known. Thirteen
audit pins in this repo stopped reproducing while the source tree and the dataset were
byte-identical to the commit that recorded them, because nothing recorded which numpy,
pandas, Python or BLAS had been in the room. This module is that record.

Every audit artifact written through :func:`write_json`, :func:`stamped` or the scripts'
own writers now carries a ``numeric_stack`` block. It is a record, not a check: it never
raises, and a missing optional package is reported as ``absent`` rather than guessed.

Nothing here is published to an unauthenticated endpoint. It belongs in artifacts, which
are read by people auditing a number.
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Union

#: Key the block is stored under inside an artifact.
STACK_KEY = "numeric_stack"

#: Packages whose versions can move a floating-point result. ``numba`` compiles the hot
#: loops and ``scipy`` supplies the interpolants, so both belong in the record.
_TRACKED = ("numpy", "pandas", "scipy", "numba")


def _version(module_name: str) -> str:
    try:
        module = __import__(module_name)
    except Exception:  # pragma: no cover - a missing optional package is a fact, not an error
        return "absent"
    return str(getattr(module, "__version__", "unknown"))


def numeric_stack() -> Dict[str, str]:
    """The versions that produced this process's numbers."""
    stack: Dict[str, str] = {
        "python": platform.python_version(),
        "python_full": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
    }
    for name in _TRACKED:
        stack[name] = _version(name)
    return stack


def stamped(obj: Any, key: str = STACK_KEY) -> Any:
    """Return ``obj`` with the stack block attached, when it is a mapping.

    An existing block is never overwritten: a caller that already recorded the stack of
    the process that really computed the numbers keeps it.
    """
    if isinstance(obj, dict):
        obj.setdefault(key, numeric_stack())
    return obj


def write_json(path: Union[str, Path], obj: Any, **dump_kwargs: Any) -> None:
    """Write an artifact with the stack block stamped into it."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(stamped(obj), handle, **dump_kwargs)


def describe(stack: Optional[Dict[str, str]] = None) -> str:
    """One line a report can print, e.g. ``python 3.11.9 numpy 2.2.6 pandas 2.3.2``."""
    stack = numeric_stack() if stack is None else stack
    parts = [f"{name} {stack.get(name, 'unknown')}" for name in ("python",) + _TRACKED]
    return " ".join(parts)
