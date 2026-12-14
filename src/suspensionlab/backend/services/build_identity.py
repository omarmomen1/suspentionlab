"""Public build identity for /health and /ready.

Four facts, all safe to publish: the commit, when the image was built, whether the
compiled kinematics core is loaded, and the versions the running interpreter
actually resolved. Never add environment values, hosts, keys or paths here: the
endpoints are unauthenticated.

The version block exists because a lock file states what should be installed and
nothing outside the process could state what was. CI once resolved numpy 2.2 while
the freeze recorded 2.4, and every number the solver produced came from a build no
file described. This is the fact that makes that visible from outside.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

UNKNOWN = "unknown"
_COMMIT_ENV_CHAIN = ("GIT_COMMIT", "RENDER_GIT_COMMIT", "SOURCE_COMMIT", "COMMIT_SHA", "GITHUB_SHA")
_BUILD_TIME_FILE = Path(os.getenv("BUILD_TIME_FILE", "/app/BUILD_TIME"))
_BUILD_COMMIT_FILE = Path(os.getenv("BUILD_COMMIT_FILE", "/app/BUILD_COMMIT"))
_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _image_commit() -> str | None:
    """The commit this image was built from, when the build recorded one.

    The Dockerfile writes it in the same step as BUILD_TIME, so the two describe one
    build. It wins over the environment: a platform commit variable names the deploy,
    which is newer than the image whenever a commit changes nothing the image copies,
    and that deploy commit printed beside an older build time reads as a build that
    never happened.
    """
    try:
        value = _BUILD_COMMIT_FILE.read_text().strip()
    except OSError:
        return None
    return value.lower() if _COMMIT_RE.match(value) else None


def build_commit() -> str | None:
    """The commit this build came from, or None when nothing recorded one.

    The image's own record wins over the environment, for the reason _image_commit gives.
    This is the single resolver for the whole app: /health, /ready and every report call it,
    so two surfaces can never name two different builds for the same process.
    """
    recorded = _image_commit()
    if recorded:
        return recorded
    for name in _COMMIT_ENV_CHAIN:
        value = (os.getenv(name) or "").strip()
        # A value that is not a hex SHA is dropped, never echoed.
        if _COMMIT_RE.match(value):
            return value.lower()
    return None


def _commit() -> str:
    return build_commit() or UNKNOWN


def _build_time() -> str:
    try:
        value = _BUILD_TIME_FILE.read_text().strip()
    except OSError:
        value = (os.getenv("BUILD_TIMESTAMP") or "").strip()
    return value if _TIME_RE.match(value) else UNKNOWN


# (published name, distribution name). Published as plain versions: a library
# version is not a secret, and it is the one runtime fact a caller can act on.
_RUNTIME_PACKAGES = (
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("numba", "numba"),
    ("llvmlite", "llvmlite"),
    ("pandas", "pandas"),
    ("sqlalchemy", "SQLAlchemy"),
    ("pydantic", "pydantic"),
)


def _runtime() -> dict:
    """Versions the running interpreter resolved, read without importing them.

    A package that is not installed reports "absent" rather than raising: /health
    must answer on a broken image, which is the moment its answer matters most.
    """
    import sys
    from importlib import metadata

    versions = {"python": sys.version.split()[0]}
    for published, distribution in _RUNTIME_PACKAGES:
        try:
            versions[published] = metadata.version(distribution)
        except Exception:
            versions[published] = "absent"
    return versions


def build_identity() -> dict:
    from suspensionlab.physics import kinematics

    return {
        "commit": _commit(),
        "build_time": _build_time(),
        "native_core_loaded": bool(kinematics._HAVE_CPP),
        "runtime": _runtime(),
    }
