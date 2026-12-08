"""Real build identity for reports and signed records.

Returns the git commit injected by CI/deploy. When none is set it returns the literal
"UNSET". It never invents a release id (wave 52; replaces the old "BUILD-REL-2026.1" fallback).
"""
import os

UNSET = "UNSET"
_ENV_CHAIN = (
    "GIT_COMMIT",
    "VERCEL_GIT_COMMIT_SHA",
    "RENDER_GIT_COMMIT",
    "SOURCE_COMMIT",
    "COMMIT_SHA",
    "GITHUB_SHA",
)


def resolve_build_id() -> str:
    for name in _ENV_CHAIN:
        value = (os.getenv(name) or "").strip()
        if value:
            return value
    return UNSET
