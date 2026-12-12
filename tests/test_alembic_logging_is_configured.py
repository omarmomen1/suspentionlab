"""Alembic's own logger has to reach the deploy log.

The production deploy runs `alembic upgrade head` against Neon. `alembic/env.py` never called
`fileConfig`, so the `[logger_alembic] level = INFO` in `alembic.ini` was never applied: a successful
upgrade printed nothing at all. A deploy log that says nothing is indistinguishable from a migration
that never ran, and the one fact a migration-carrying deploy exists to prove is which revision it
applied. The deploy that widened `shared_reports.provenance` completed in 2.7 seconds with no
revision line in its log, so the applied revision had to be established from the database instead.

This runs the real command and reads its output. It does not assert that `env.py` contains a call to
`fileConfig`; it asserts that the logger emits.

`UPGRADE_TARGET` is the deepest revision this chain reaches on SQLite: a later migration creates a
JSONB column, which SQLite cannot render, so `upgrade head` needs Postgres. Two revisions are enough
to prove the point - the logger either emits during an upgrade or it does not.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]

UPGRADE_TARGET = "743884f94247"


def test_an_upgrade_names_the_revision_it_applied():
    with tempfile.TemporaryDirectory() as tmp:
        database = pathlib.Path(tmp) / "migrated.db"
        env = dict(
            os.environ,
            PYTHONPATH=str(ROOT / "src"),
            DATABASE_URL=f"sqlite:///{database}",
        )
        completed = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", UPGRADE_TARGET],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, f"the upgrade itself failed:\n{output[-2000:]}"
    assert "INFO  [alembic.runtime.migration] Running upgrade" in output, (
        "alembic logged nothing at INFO while applying the chain, so a deploy log cannot show "
        f"which revision it ran:\n{output[-2000:]}"
    )
    assert UPGRADE_TARGET in output, (
        f"the revision {UPGRADE_TARGET} was never named in the upgrade output:\n{output[-2000:]}"
    )
