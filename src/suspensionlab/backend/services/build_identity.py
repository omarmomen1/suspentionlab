"""Public build identity for /health and /ready.

Only three facts, all safe to publish: the commit, when the image was built, and
whether the compiled kinematics core is loaded. Never add environment values,
hosts, keys or paths here: the endpoints are unauthenticated.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

UNKNOWN = "unknown"
_COMMIT_ENV_CHAIN = ("GIT_COMMIT", "RENDER_GIT_COMMIT", "SOURCE_COMMIT", "COMMIT_SHA", "GITHUB_SHA")
_BUILD_TIME_FILE = Path(os.getenv("BUILD_TIME_FILE", "/app/BUILD_TIME"))
_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _commit() -> str:
    for name in _COMMIT_ENV_CHAIN:
        value = (os.getenv(name) or "").strip()
        # A value that is not a hex SHA is dropped, never echoed.
        if _COMMIT_RE.match(value):
            return value.lower()
    return UNKNOWN


def _build_time() -> str:
    try:
        value = _BUILD_TIME_FILE.read_text().strip()
    except OSError:
        value = (os.getenv("BUILD_TIMESTAMP") or "").strip()
    return value if _TIME_RE.match(value) else UNKNOWN


def build_identity() -> dict:
    from suspensionlab.physics import kinematics

    return {
        "commit": _commit(),
        "build_time": _build_time(),
        "native_core_loaded": bool(kinematics._HAVE_CPP),
    }
