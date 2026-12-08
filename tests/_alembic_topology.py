"""One place that answers "which revision is the Alembic head, and is the tree linear?"

Six tests used to carry their own copy of that answer as a literal list of revision ids.
A new migration then failed five of them at once, and the sixth had already gone stale
without anyone noticing, because it skips when there is no Postgres to migrate. The head
is not a fact to copy: it is what alembic reports. The invariant worth asserting is that
there is exactly one head and that it descends from the revision that was newest when
this helper was written.
"""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[1]

# The newest revision when this helper was written. Every later migration must chain off
# it, so this is a floor rather than a list: it never needs editing, and a history that
# stops descending from it (renumbered, reverted or re-parented) fails loudly.
HEAD_FLOOR = "e4a7c1d9b2f6"


def script_directory(root: Path | None = None) -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str((root or ROOT) / "alembic.ini")))


def single_head(script: ScriptDirectory | None = None) -> str:
    """Return the single Alembic head, asserting the tree is linear above the floor."""
    script = script or script_directory()
    heads = script.get_heads()
    assert len(heads) == 1, f"Expected exactly 1 Alembic head, got {heads}"

    head = heads[0]
    seen: list[str] = []
    revision: str | None = head
    while revision is not None:
        assert revision not in seen, f"Alembic history loops at {revision}"
        seen.append(revision)
        if revision == HEAD_FLOOR:
            return head
        down = script.get_revision(revision).down_revision
        assert isinstance(down, str), (
            f"{revision} has down_revision {down!r}: the history branched or merged, and "
            f"{HEAD_FLOOR} must stay on a single-parent chain"
        )
        revision = down
    raise AssertionError(f"The head {head} does not descend from {HEAD_FLOOR}")
