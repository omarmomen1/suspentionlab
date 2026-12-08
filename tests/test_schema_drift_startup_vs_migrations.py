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

Two halves:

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


def _connect(url, dbname):
    import psycopg2

    q = dict(url.query)
    return psycopg2.connect(
        host=q.get("host") or url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        dbname=dbname,
    )


@pytest.fixture(scope="module")
def migrated_database():
    """A throwaway database built by the real chain, the way deploy runs it."""
    pytest.importorskip("psycopg2", reason=_POSTGRES_ONLY_REASON)

    url = _admin_url()
    if url is None:
        pytest.skip(_POSTGRES_ONLY_REASON)
    name = "drift_" + uuid.uuid4().hex[:8]
    try:
        admin = _connect(url, url.database or "postgres")
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"{_POSTGRES_ONLY_REASON} PostgreSQL not reachable: {exc}")
    admin.autocommit = True
    admin.cursor().execute(f'CREATE DATABASE "{name}"')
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
        admin.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()


def _chain_schema(migrated) -> dict:
    url, name = migrated
    conn = _connect(url, name)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public'"
        )
        schema: dict = {}
        for table, column in cur.fetchall():
            schema.setdefault(table, set()).add(column)
        return schema
    finally:
        conn.close()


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
    vanished = sorted(KNOWN_CHAIN_ONLY_TABLES - extra)

    assert not unexpected and not vanished, (
        "the set of tables that exist only in the migration chain changed. Either a "
        "migration created a table nothing models (model it, or add it to "
        "KNOWN_CHAIN_ONLY_TABLES with the reason it stays unmodelled), or a known "
        "chain-only table was dropped (remove it from KNOWN_CHAIN_ONLY_TABLES):\n"
        + "".join(f"  new in the chain, no model: {table}\n" for table in unexpected)
        + "".join(f"  listed but no longer in the chain: {table}\n" for table in vanished)
    )
