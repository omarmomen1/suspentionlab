"""Concurrent signups must each get their own SimulationRun.seq.

`seq` is unique and is allocated as `max(seq) + 1`. Two signups that read the max
before either commits take the same number; the second insert hits the unique
constraint, and the register route turns that IntegrityError into 503 "Account
setup hit a temporary conflict. Nothing was created; please try again." The user
sees their first submit fail and their second work.

This needs a real PostgreSQL: the allocation has to be able to interleave across
connections, which SQLite serialises away. Set SL_TEST_PG_URL to run it.
"""

import asyncio
import os
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

PG_URL = os.environ.get("SL_TEST_PG_URL", "")
SCHEMA = "seqrace"


@pytest.fixture
async def maker(postgres_container):
    """A PostgreSQL session factory with its own schema.

    PostgreSQL because the allocation has to be able to interleave across
    connections, which SQLite serialises away. Its own schema so it does not
    disturb the tables other tests put in the shared container.
    """
    from sqlalchemy import text as sa_text

    from suspensionlab.backend.database.core import Base

    url = PG_URL or (postgres_container.get_connection_url() if postgres_container else "")
    if not url:
        pytest.skip("needs PostgreSQL: set SL_TEST_PG_URL or install testcontainers")
    if "+asyncpg" not in url:
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": SCHEMA}})
    async with engine.begin() as conn:
        await conn.execute(sa_text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        await conn.execute(sa_text(f"CREATE SCHEMA {SCHEMA}"))
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.execute(sa_text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    await engine.dispose()


def _run(seq, label, user_id):
    from suspensionlab.backend.database.models.simulation_run import SimulationRun

    return SimulationRun(
        seq=seq,
        label=label,
        user_id=user_id,
        simulation_type="quarter_car",
        params={},
        result={},
        software_version="test",
        physics_version="test",
        solver_version="test",
        params_hash="0" * 64,
        result_hash="0" * 64,
        input_hash="0" * 64,
    )


async def test_concurrent_signups_each_get_a_distinct_run_seq(maker):
    """Four people submit the signup form at the same moment.

    Every one of them must end up with an account and a baseline run. Before the
    fix, the ones that lose the seq race raise IntegrityError, and the route
    reports 503.
    """
    from suspensionlab.backend.database.models.simulation_run import SimulationRun
    from suspensionlab.backend.services.trial_service import TrialService

    tag = uuid.uuid4().hex[:8]

    async def signup(i):
        async with maker() as db:
            return await TrialService.create_trial_organization(
                db=db,
                email=f"race-{tag}-{i}@example.com",
                password="Testpassword1!",
                name=f"Race {i}",
            )

    results = await asyncio.gather(*(signup(i) for i in range(4)), return_exceptions=True)
    failures = [r for r in results if isinstance(r, BaseException)]
    assert not failures, f"a concurrent signup failed instead of getting an account: {failures!r}"

    async with maker() as db:
        seqs = (await db.execute(SimulationRun.__table__.select().with_only_columns(SimulationRun.seq))).scalars().all()
    assert len(seqs) == len(set(seqs)) == 4, f"seq values handed out: {sorted(seqs)}"


async def test_second_allocator_waits_for_the_first_to_commit(maker):
    """The allocation must not read max(seq) while another transaction holds one.

    Without the lock the second allocator returns immediately with a number that
    is already spoken for. With it, the second waits for the first to commit and
    then takes the next number.
    """
    from suspensionlab.backend.core.run_sequence import next_run_seq

    async with maker() as first, maker() as second:
        seq_first = await next_run_seq(first)
        first.add(_run(seq_first, f"RUN-{seq_first:06d}", uuid.uuid4()))

        waiting = asyncio.create_task(next_run_seq(second))
        await asyncio.sleep(0.3)
        waited = not waiting.done()

        await first.commit()
        seq_second = await asyncio.wait_for(waiting, timeout=10)

    assert waited, (
        "the second allocator did not wait for the first to commit, so it can hand "
        "out a seq that is already taken"
    )
    assert seq_second == seq_first + 1, f"first={seq_first} second={seq_second}"
