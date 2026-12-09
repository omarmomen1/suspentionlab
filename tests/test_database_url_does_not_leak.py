"""Importing the e2e module must not leave its SQLite DATABASE_URL behind for other modules.

tests/test_integration_e2e.py points DATABASE_URL at a throwaway SQLite file before it imports
the app. Because collection imports every test module into one process, that value used to stay
set for everything imported afterwards, so tests/test_url.py skipped its Postgres connection
check with "DATABASE_URL is not configured for PostgreSQL" in a serial run while a sharded run
passed. These tests pin the restore.
"""
import os

import pytest

from tests import test_integration_e2e as e2e


def test_the_module_remembers_what_it_found():
    assert hasattr(e2e, "_DATABASE_URL_BEFORE_THIS_MODULE")


def test_restore_puts_the_previous_value_back(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./test.db")
    e2e._restore_database_url()
    assert os.environ.get("DATABASE_URL") == e2e._DATABASE_URL_BEFORE_THIS_MODULE


def test_restore_removes_the_variable_when_the_process_had_none(monkeypatch):
    monkeypatch.setattr(e2e, "_DATABASE_URL_BEFORE_THIS_MODULE", None)
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./test.db")
    e2e._restore_database_url()
    assert "DATABASE_URL" not in os.environ
