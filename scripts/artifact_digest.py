"""Digests for artifacts a freeze pins.

A byte-exact SHA-256 over a file that writes its own generation timestamp is a pin that can never
verify twice: the bytes change on every run while the content it is meant to pin does not. For
those artifacts the pin is taken over a normalized form instead - the same JSON with the declared
timestamp fields removed - so the digest is a statement about the content, which is what a freeze
is for. The raw digest is still recorded, for the record, and is not what the freeze asserts.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

# Field names an artifact writes about when it was generated rather than about what it computed.
TIMESTAMP_FIELDS = (
    "timestamp_iso",
    "generated_at",
    "generated_at_iso",
    "generation_timestamp_iso",
    "execution_timestamp_iso",
    "created_at",
    "run_timestamp_iso",
)


def _strip(value, excluded: frozenset):
    if isinstance(value, dict):
        return {k: _strip(v, excluded) for k, v in value.items() if k not in excluded}
    if isinstance(value, list):
        return [_strip(v, excluded) for v in value]
    return value


def normalized_json_digest(path: str | Path, excluded=TIMESTAMP_FIELDS) -> str:
    """SHA-256 over the JSON content with the excluded fields removed, keys sorted."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    stripped = _strip(data, frozenset(excluded))
    payload = json.dumps(stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def describe(path: str | Path, excluded=TIMESTAMP_FIELDS) -> dict:
    """The ledger entry for one artifact: the raw digest for the record, the normalized one for the pin."""
    p = Path(path)
    raw = hashlib.sha256(p.read_bytes()).hexdigest()
    entry = {"sha256": raw, "size_bytes": p.stat().st_size}
    if p.suffix == ".json":
        present = sorted({k for k in _all_keys(json.loads(p.read_text(encoding="utf-8"))) if k in set(excluded)})
        if present:
            entry["sha256_normalized"] = normalized_json_digest(p, excluded)
            entry["normalized_excludes"] = present
            entry["sha256_superseded_by_normalized"] = True
    return entry


def _all_keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _all_keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _all_keys(v)
