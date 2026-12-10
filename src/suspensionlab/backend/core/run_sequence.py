"""One place that hands out `SimulationRun.seq`.

`seq` is globally unique and was allocated as `max(seq) + 1` at four call sites.
Two transactions that read the max before either commits take the same number,
and the second insert fails the unique constraint. In the register route that
IntegrityError is reported as 503 "Account setup hit a temporary conflict.
Nothing was created; please try again.", which a user sees as "my first submit
failed and the second worked". Ten people clicking one signup link at the same
time is exactly that pattern.

The two artefact writers guarded the allocation with a process-local asyncio
lock; the trial seeding did not, so a signup could collide with another signup,
or with a run being recorded at that moment. A process-local lock also does not
survive more than one worker or instance.

On PostgreSQL the allocation takes a transaction-scoped advisory lock, so the
read of max(seq) and the insert that uses it cannot interleave with another
allocator, in this process or any other. The lock is released by the commit or
rollback that ends the transaction. Other dialects (SQLite in tests) serialise
writers themselves and skip the lock.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, text

from suspensionlab.backend.database.models.simulation_run import SimulationRun

# Arbitrary but fixed: one lock for the whole allocation, so every allocator
# queues behind the same key. "SIMR" in hex.
_RUN_SEQ_LOCK_KEY = 0x53494D52


def _dialect_name(db: Any) -> str | None:
    try:
        return db.get_bind().dialect.name
    except Exception:
        return None


async def next_run_seq(db: Any) -> int:
    """Return the next `SimulationRun.seq` for the caller's open transaction.

    The caller must insert the row and commit in the same transaction, which is
    what holds the lock until the row is visible to the next allocator.
    """
    if _dialect_name(db) == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": _RUN_SEQ_LOCK_KEY}
        )
    seq = (await db.execute(select(func.max(SimulationRun.seq)))).scalar()
    return int(seq or 0) + 1
