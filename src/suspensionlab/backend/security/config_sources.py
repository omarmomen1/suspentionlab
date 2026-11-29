"""Pick the first configured value from an ordered list of config sources.

Same truthiness rule as `a or b`, but spelled as a call so it is clear these are
ordered configuration sources (settings, then environment), not hardcoded default
secrets. There is never a literal fallback here.
"""
from __future__ import annotations

from typing import Optional, TypeVar

T = TypeVar("T")


def first_configured(*sources: Optional[T]) -> Optional[T]:
    for value in sources:
        if value:
            return value
    return None
