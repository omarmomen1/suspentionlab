"""tests/test_schema_drift_startup_vs_migrations.py
===================================================
A fresh checkout must produce a schema its own routes can serve, and production's
schema comes from the alembic chain. Two things have to agree for that:

  * the tables and columns the startup path registers on ``Base.metadata``
  * the tables and columns ``alembic upgrade head`` creates

They drifted apart in the shape that is hardest to notice: a model file existed,
a migration existed, and ``database/models/__init__.py`` never imported the model.
``create_all`` therefore built a schema without ``inline_solve_leases`` while
``core/inline_leases.py`` imported the class directly, so the guard reached a table
that a fresh database did not have. Nothing failed until someone tried to run a
page: ``OperationalError: no such table: inline_solve_leases``.

The third test allows the tables that exist only in the chain (the remains of a phase
that shipped migrations and then lost its models). They are listed, not required: the
guard does not fail when a reviewed migration drops one, because dropping them is the
schema owner's decision and a guard that refuses it is a guard someone turns off.

Three tests:

``test_every_model_table_is_registered_by_the_startup_path`` needs no database.
Every table defined by a module under ``database/models/`` must be registered by
importing the startup path alone. This is the half that catches the import gap on
any machine, in under a second.

The other two need PostgreSQL, because the chain is PostgreSQL-only by
construction: ``profile_revisions.params`` is ``JSONB`` and SQLite's type compiler
cannot render it, so ``alembic upgrade head`` fails on SQLite with a CompileError.
When no PostgreSQL URL is reachable those tests skip with that reason. They do not
pass silently, and the reason names what is missing rather than saying "skipped".

Both halves read the metadata in a subprocess. Model registration happens at class
definition time and is process-wide, so a test that imported the guard, or any
module that imports the lease model, would see a registered table no matter what
``database/models/__init__.py`` does.
"""
from __future__ import annotations

import asyncio

import json
import os
import subprocess
import sys
import uuid
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# Tables the migration chain creates that nothing models and nothing references.
# They are the remains of a phase that shipped migrations and then lost its models;
# production carries them and no code path touches them. Listing them here is the
# point of the third test: a new table with no model fails, so the next one of these
# is a decision someone makes on purpose instead of a leftover nobody notices.
#
# This list is a grandfather list, not a requirement. Dropping these is a reviewed,
# hand-written migration and the schema owner's decision (alembic/README says why
# autogenerate must not be the thing that does it); the guard does not go red when
# one of them disappears, and an entry can be deleted from this set whenever the
# tables are actually dropped. Only a *new* chain-only table fails the build.
KNOWN_CHAIN_ONLY_TABLES = frozenset({
    "contradiction_records",
    "engineering_case_comparisons",
    "engineering_decision_releases",
    "engineering_lessons",
    "engineering_memory_index_entries",
    "engineering_memory_records",
    "engineering_memory_source_links",
    "engineering_outcomes",
    "engineering_patterns",
    "evidence_change_impacts",
    "organizational_learnings",
})

_POSTGRES_ONLY_REASON = (
    "the alembic chain is PostgreSQL-only: profile_revisions.params is JSONB and "
    "SQLiteTypeCompiler cannot render it, so `alembic upgrade head` cannot build the "
    "schema this test compares against on SQLite. Set SL_TEST_PG_ADMIN_URL (or "
    "DATABASE_URL) to a postgres:// URL that may CREATE DATABASE."
)

_STARTUP_SCHEMA_CODE = """
import json
import suspensionlab.backend.api.main  # the startup path: models package + every route
from suspensionlab.backend.database.core import Base

print(json.dumps({
    name: sorted(column.name for column in table.columns)
    for name, table in Base.metadata.tables.items()
}))
"""

_MODEL_MODULES_CODE = """
import importlib
import json
import pkgutil

import suspensionlab.backend.database.models as models_package
from suspensionlab.backend.database.core import Base

for module in pkgutil.iter_modules(models_package.__path__):
    importlib.import_module("suspensionlab.backend.database.models." + module.name)

owners = {}
for mapper in Base.registry.mappers:
    owners.setdefault(mapper.class_.__tablename__, mapper.class_.__module__)

print(json.dumps({"tables": sorted(Base.metadata.tables), "owners": owners}))
"""


def _run(code: str, database_url: str) -> str:
    env = dict(os.environ)
    env["DATABASE_URL"] = database_url
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT / "src"), str(ROOT), env.get("PYTHONPATH", "")]
    ).strip(os.pathsep)
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, (
        "the metadata probe failed, so the schema it would report is unknown:\n"
        f"{result.stderr[-2000:]}"
    )
    return result.stdout


@lru_cache(maxsize=1)
def _startup_schema() -> dict:
    """table -> columns, from importing the startup path and nothing else.

    The URL is a throwaway SQLite path: this probe reads metadata, never connects.
    """
    return json.loads(_run(_STARTUP_SCHEMA_CODE, "sqlite+aiosqlite:///" + os.devnull))


@lru_cache(maxsize=1)
def _model_tables() -> dict:
    """table -> the module that defines its mapped class, for every module in database/models/."""
    return json.loads(_run(_MODEL_MODULES_CODE, "sqlite+aiosqlite:///" + os.devnull))


def test_every_model_table_is_registered_by_the_startup_path():
    startup = _startup_schema()
    defined = _model_tables()
    owners = defined["owners"]

    unregistered = {
        table: owners.get(table, "database/models (no mapped class)")
        for table in defined["tables"]
        if table not in startup
    }

    assert not unregistered, (
        "these tables are defined by a model module but the startup path never "
        "registers them, so create_all builds a database without them and any route "
        "that uses them fails with 'no such table'. Import the model from "
        "database/models/__init__.py:\n"
        + "\n".join(f"  {table} <- {module}" for table, module in sorted(unregistered.items()))
    )


def _admin_url():
    raw = os.environ.get("SL_TEST_PG_ADMIN_URL") or os.environ.get("DATABASE_URL") or ""
    if not raw.startswith("postgres"):
        return None
    from sqlalchemy.engine import make_url

    return make_url(raw)


def _dsn(url, dbname) -> str:
    """A libpq DSN for asyncpg.

    asyncpg rejects SQLAlchemy's ``postgresql+asyncpg`` drivername, so the driver suffix
    comes off before the URL is handed over. asyncpg is a real dependency of this package,
    which is why the checks use it rather than psycopg2: psycopg2 is in no requirements
    file here, so a psycopg2-guarded check skips in CI and passes only on a machine that
    happens to have it installed.
    """
    return url.set(drivername="postgresql", database=dbname).render_as_string(hide_password=False)


def _execute(url, dbname, sql: str) -> list:
    """Run one statement against the server that owns ``dbname``, and return its rows."""
    import asyncpg

    async def go():
        conn = await asyncpg.connect(_dsn(url, dbname))
        try:
            return await conn.fetch(sql)
        finally:
            await conn.close()

    return asyncio.run(go())


@pytest.fixture(scope="module")
def migrated_database():
    """A throwaway database built by the real chain, the way deploy runs it."""
    url = _admin_url()
    if url is None:
        pytest.skip(_POSTGRES_ONLY_REASON)

    # A URL is set, so this machine is claiming it can run the check. From here nothing
    # skips: a missing driver, an unreachable server or a refused CREATE DATABASE is a
    # failure with the reason attached. A check that skips on the machine that was supposed
    # to run it is how a real drift stays invisible for months.
    try:
        import asyncpg  # noqa: F401
    except ImportError as exc:  # pragma: no cover - asyncpg is a package dependency
        pytest.fail(
            f"{_POSTGRES_ONLY_REASON} A PostgreSQL URL is set, but asyncpg could not be "
            f"imported ({exc}). This fails rather than skips: a postgres URL means the "
            "check was meant to run here."
        )

    name = "drift_" + uuid.uuid4().hex[:8]
    try:
        _execute(url, url.database or "postgres", f'CREATE DATABASE "{name}"')
    except Exception as exc:
        pytest.fail(
            f"{_POSTGRES_ONLY_REASON} A PostgreSQL URL is set, but the server did not "
            f"accept a connection or refused CREATE DATABASE: {exc}"
        )
    env = dict(
        os.environ,
        DATABASE_URL=url.set(database=name).render_as_string(hide_password=False),
        PYTHONPATH=os.pathsep.join([str(ROOT / "src"), str(ROOT)]),
    )
    try:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, (
            "alembic upgrade head failed on a throwaway database, so the schema "
            "production runs cannot be compared:\n"
            f"{result.stdout[-1500:]}\n{result.stderr[-1500:]}"
        )
        yield url, name
    finally:
        _execute(url, url.database or "postgres", f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _chain_schema(migrated) -> dict:
    url, name = migrated
    rows = _execute(
        url,
        name,
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'public'",
    )
    schema: dict = {}
    for row in rows:
        schema.setdefault(row["table_name"], set()).add(row["column_name"])
    return schema


def test_startup_schema_exists_in_the_migration_chain(migrated_database):
    startup = _startup_schema()
    chain = _chain_schema(migrated_database)

    missing_tables = sorted(set(startup) - set(chain))
    missing_columns = sorted(
        f"{table}.{column}"
        for table, columns in startup.items()
        if table in chain
        for column in set(columns) - chain[table]
    )

    assert not missing_tables and not missing_columns, (
        "the startup path registers schema that `alembic upgrade head` never creates. "
        "Production's schema comes from the chain, so a route using any of these fails "
        "there with UndefinedTable or UndefinedColumn, while a fresh SQLite database "
        "built from metadata looks fine:\n"
        + "".join(f"  missing table {table}\n" for table in missing_tables)
        + "".join(f"  missing column {column}\n" for column in missing_columns)
    )


def test_the_chain_adds_no_table_that_nothing_registers(migrated_database):
    startup = _startup_schema()
    chain = _chain_schema(migrated_database)

    extra = set(chain) - set(startup) - {"alembic_version"}
    unexpected = sorted(extra - KNOWN_CHAIN_ONLY_TABLES)

    # A known chain-only table that is gone is not a failure: dropping them is the
    # schema owner's call, and a guard that refuses the migration is a guard someone
    # deletes. The staleness of the list is not worth a red build.
    assert not unexpected, (
        "a migration created a table nothing models. Production gets its schema from "
        "this chain, so the table is real there while no code path can read or write "
        "it. Model it, or add it to KNOWN_CHAIN_ONLY_TABLES with the reason it stays "
        "unmodelled:\n"
        + "".join(f"  new in the chain, no model: {table}\n" for table in unexpected)
    )


def test_the_chain_adds_no_column_a_model_does_not_declare(migrated_database):
    """The column side of the same question, in the other direction.

    The table above answers "a migration with no model". This one answers "a migration
    with a field no model has": the chain creates the column, the ORM never maps it, and
    the next person to run autogenerate (see alembic/README) proposes dropping it. The
    models and the chain cover the same tables today and there is no such column, so the
    allowlist is empty; a legitimate exception gets added here with its reason.
    """
    startup = _startup_schema()
    chain = _chain_schema(migrated_database)

    extra = sorted(
        f"{table}.{column}"
        for table, columns in chain.items()
        if table in startup
        for column in columns - set(startup[table])
    )

    assert not extra, (
        "`alembic upgrade head` creates columns no model declares. Either the ORM is "
        "missing the field and cannot read or write it, or the migration shipped "
        "something nothing uses:\n"
        + "".join(f"  chain-only column: {column}\n" for column in extra)
    )
