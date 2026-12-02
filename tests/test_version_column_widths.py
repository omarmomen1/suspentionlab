"""A stamped physics version must fit the column it is written to.

SQLite ignores VARCHAR length, so the test suite passed while PostgreSQL rejected
every experiment run with "value too long for type character varying(50)".
Checking the declared widths catches that without a PostgreSQL server.
"""
import importlib
import pkgutil

import suspensionlab.backend.database.models as models_pkg
from suspensionlab.backend.database.core import Base
from suspensionlab.physics.vnv.framework import PHYSICS_VERSION

# Columns the code fills with PHYSICS_VERSION itself.
STAMPED = {
    ("engineering_experiments", "model_version"),
    ("simulation_runs", "physics_version"),
    ("shared_reports", "physics_version"),
    ("timeline_events", "model_version"),
}


def _load_all_models() -> None:
    for mod in pkgutil.iter_modules(models_pkg.__path__):
        importlib.import_module(f"{models_pkg.__name__}.{mod.name}")


def test_stamped_version_columns_fit_physics_version():
    _load_all_models()
    for table, column in sorted(STAMPED):
        col = Base.metadata.tables[table].columns[column]
        assert col.type.length >= len(PHYSICS_VERSION), (
            f"{table}.{column} is VARCHAR({col.type.length}) but PHYSICS_VERSION is {len(PHYSICS_VERSION)} characters"
        )


def test_experiment_version_columns_accept_null():
    _load_all_models()
    cols = Base.metadata.tables["engineering_experiments"].columns
    for name in ("author", "vehicle_version", "setup_version", "model_version"):
        assert cols[name].nullable, f"engineering_experiments.{name} must allow NULL"


def test_migration_widens_every_stamped_column():
    from pathlib import Path
    text = Path("alembic/versions/b6c7d8e9f0a1_widen_version_columns.py").read_text()
    for table in ("engineering_experiments", "simulation_runs", "shared_reports"):
        assert f'batch_alter_table("{table}")' in text
