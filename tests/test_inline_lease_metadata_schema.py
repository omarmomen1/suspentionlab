"""
tests/test_inline_lease_metadata_schema.py
==========================================
The inline concurrency cap is enforced by a row in ``inline_solve_leases``.
Until this change that table was absent from ``Base.metadata``: the model existed
at ``database/models/inline_solve_lease.py``, but ``database/models/__init__.py``
never imported it. Production had the table only because migration
``e4a7c1d9b2f6`` creates it, and ``core/inline_leases.py`` reached the model by
importing its module directly.

Anything that builds a schema from metadata - every test run, a fresh clone, any
``create_all`` - therefore had no lease table at all, so the guard those tests
were meant to exercise could not have worked in them.

Everything here runs in fresh interpreters, and the schema and the guard run in
*two different ones*, for a reason: registration happens at class definition time
and is process-wide, so a single process that imports the guard has already
registered the model and would pass no matter what the models package does. The
first process builds the schema from metadata alone and never imports the guard.
The second process opens that schema and asks the guard to enforce the cap. If
the models package does not register the model, the table is simply not there and
the second process fails with ``no such table: inline_solve_leases``.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

REGISTRATION_PROGRAM = """
import suspensionlab.backend.database.models
from suspensionlab.backend.database.core import Base

assert 'inline_solve_leases' in Base.metadata.tables, (
    'inline_solve_leases is missing from Base.metadata: the models package does '
    'not import the model, so nothing that builds a schema from metadata '
    'creates the table'
)
print('lease table registered')
"""

SCHEMA_PROGRAM = """
import asyncio
import os

from sqlalchemy.ext.asyncio import create_async_engine

import suspensionlab.backend.database.models  # noqa: F401  (register every model)
from suspensionlab.backend.database.core import Base


async def main() -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{os.environ['SL_SCHEMA_DB']}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


asyncio.run(main())
print('schema built from metadata')
"""

CAP_PROGRAM = """
import asyncio
import os
import uuid

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import suspensionlab.backend.database.models  # noqa: F401  (register every model)
from suspensionlab.backend.core import inline_leases


async def main() -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{os.environ['SL_SCHEMA_DB']}")
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    # The guard opens its own short-lived session rather than borrowing the
    # request's, so point it at this database explicitly.
    inline_leases._session_factory = lambda: factory()

    user_id = uuid.uuid4()
    first = await inline_leases.acquire_lease(
        user_id=user_id, plan='FREE', route='/api/v1/solve'
    )
    assert isinstance(first, uuid.UUID), first

    try:
        await inline_leases.acquire_lease(
            user_id=user_id, plan='FREE', route='/api/v1/solve'
        )
    except HTTPException as refusal:
        assert refusal.status_code == 429, refusal.status_code
        assert 'concurrency limit reached' in str(refusal.detail).lower(), refusal.detail
    else:
        raise AssertionError(
            'the second solve was allowed while the first still held a lease'
        )

    # Releasing the lease lets the same account run again, so the refusal above
    # was the held row and not some other route to a 429.
    await inline_leases.release_lease(first)
    again = await inline_leases.acquire_lease(
        user_id=user_id, plan='FREE', route='/api/v1/solve'
    )
    assert isinstance(again, uuid.UUID), again
    await inline_leases.release_lease(again)
    await engine.dispose()


asyncio.run(main())
print('cap enforced')
"""


def _run(program: str, **extra_env: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(PROJECT_ROOT / "src"), env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-c", program],
        capture_output=True,
        text=True,
        cwd=str(PROJECT_ROOT),
        env=env,
        timeout=180,
    )


def test_the_models_package_registers_the_lease_table():
    result = _run(REGISTRATION_PROGRAM)
    assert result.returncode == 0, result.stderr
    # The exit status alone would only say "the program failed". The program prints this
    # line after the metadata assertion above it passed, so the test observes the fact it
    # is named for rather than a process that merely returned zero.
    assert "lease table registered" in result.stdout


def test_the_cap_refuses_a_second_solve_against_a_metadata_built_schema(tmp_path):
    schema_db = tmp_path / "metadata_only.db"

    built = _run(SCHEMA_PROGRAM, SL_SCHEMA_DB=str(schema_db))
    assert built.returncode == 0, built.stderr

    capped = _run(CAP_PROGRAM, SL_SCHEMA_DB=str(schema_db))
    assert capped.returncode == 0, capped.stderr
    assert "cap enforced" in capped.stdout
