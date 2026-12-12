"""Every generated page says which build produced it, in the page.

A generated document that cannot name its own build is a number that looks like a result. The Phase 3H
pages sat for two months reading as current because nothing in them said when they were written or from
what commit, and the only way to date one was git history - which a reader does not have.

The stamp is written into the page, immediately under its title, in one fixed form:

    _Generated from commit 4f6cf574 at 2026-12-12T09:19:11Z._

Commit and time are parameters rather than globals so a test can pin both instead of asserting on the
clock. `stamp_page` is idempotent: rewriting a page replaces an existing stamp rather than adding a
second one, so a page cannot accumulate them.
"""
from __future__ import annotations

import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

STAMP_RE = re.compile(r"^_Generated from commit ([0-9a-f]{7,40}) at (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\._$")


def current_commit(short: int = 7) -> str:
    """The commit this tree is at, or "unknown" when git cannot say (a source tarball, say)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", f"--short={short}", "HEAD"],
            capture_output=True, text=True, check=True, cwd=Path(__file__).resolve().parents[1],
        ).stdout.strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def build_stamp(commit: Optional[str] = None, now: Optional[datetime] = None) -> str:
    """The stamp line, without a trailing newline."""
    sha = commit if commit is not None else current_commit()
    when = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"_Generated from commit {sha} at {when}._"


def stamp_page(path: Path, commit: Optional[str] = None, now: Optional[datetime] = None) -> str:
    """Write the stamp into `path` under its title and return the stamp line.

    The stamp goes after the first line, which every one of these pages uses for its title, and a
    blank line follows it so markdown keeps the title and the stamp apart. An existing stamp line is
    replaced in place rather than appended, so this can run on every producer invocation.
    """
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    stamp = build_stamp(commit=commit, now=now)
    kept = [ln for ln in lines if not STAMP_RE.match(ln)]
    # Drop the blank line this function inserts, so re-running does not grow the file.
    if len(kept) > 1 and kept[1].strip() == "" and len(lines) > 1 and lines[1].strip() == "":
        kept = [kept[0]] + kept[2:]
    out = [kept[0], "", stamp, ""] + kept[1:] if kept else [stamp, ""]
    path.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
    return stamp
