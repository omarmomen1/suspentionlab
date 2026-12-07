"""Wave 18: insert-only persistence, tenant isolation, tamper detection, reversible migration."""
import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import get_db_dependency
from tests.test_tenant_isolation import _make_tenant

RUN = dict(run_id="R-1", created_at="2026-11-29T00:00:00Z", track={"id": "spa"}, car={"id": "gt3"},
           setup={"k": 1}, models={"solver": "x"}, result={"lap_time_s": 130.6}, tire_data_source="PUBLISHED_REFERENCE",
           provenance=["S-1"])
BUD = dict(run_id="R-2", reference_run_id="R-1", delta_s=-0.4,
           terms=[{"subsystem": "aero", "delta_s": -0.4, "sensitivity_id": "S-1"}])


@pytest.fixture
async def two(db_session):
    a = await _make_tenant(db_session, "RegA")
    b = await _make_tenant(db_session, "RegB")

    async def override():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override
    yield a, b
    app.dependency_overrides.pop(get_db_dependency, None)


def _c(t):
    return AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t",
                       headers={"Authorization": f"Bearer {t['token']}"})


@pytest.mark.asyncio
async def test_store_read_idempotent_immutable_and_isolated(two):
    a, b = two
    async with _c(a) as ca, _c(b) as cb:
        r = await ca.post("/api/v1/runs/records", json=RUN)
        assert r.status_code == 201 and r.json()["stored"] is True
        again = await ca.post("/api/v1/runs/records", json=RUN)
        assert again.status_code == 201 and again.json()["stored"] is False
        changed = await ca.post("/api/v1/runs/records", json={**RUN, "result": {"lap_time_s": 129.0}})
        assert changed.status_code == 409
        got = await ca.get("/api/v1/runs/records/R-1")
        assert got.status_code == 200 and got.json()["intact"] is True and got.json()["label"] == "PREDICTION"
        # another tenant cannot see it, and may reuse the id independently
        assert (await cb.get("/api/v1/runs/records/R-1")).status_code == 404
        assert (await cb.post("/api/v1/runs/records", json=RUN)).status_code == 201


@pytest.mark.asyncio
async def test_budget_persists_and_bad_budget_is_not_stored(two):
    a, _ = two
    async with _c(a) as ca:
        assert (await ca.post("/api/v1/runs/budgets", json=BUD)).status_code == 201
        got = await ca.get("/api/v1/runs/budgets/R-2")
        assert got.status_code == 200 and got.json()["budgets"][0]["intact"] is True
        bad = await ca.post("/api/v1/runs/budgets", json={**BUD, "run_id": "R-3", "delta_s": -0.9})
        assert bad.status_code == 422
        assert (await ca.get("/api/v1/runs/budgets/R-3")).status_code == 404


@pytest.mark.asyncio
async def test_tampered_row_is_reported_not_intact(two, db_session):
    from sqlalchemy import select
    from suspensionlab.backend.database.models.run_registry import ApexRunRecord
    a, _ = two
    async with _c(a) as ca:
        await ca.post("/api/v1/runs/records", json=RUN)
        row = (await db_session.execute(select(ApexRunRecord))).scalars().first()
        row.record = {**row.record, "result": {"lap_time_s": 1.0}}
        await db_session.commit()
        assert (await ca.get("/api/v1/runs/records/R-1")).json()["intact"] is False


def test_migration_is_additive_and_reversible(tmp_path, monkeypatch):
    """Run the migration chain against a scratch database instead of reading its source.

    The claim under test is that the apexsim run-registry migration only adds tables and
    can be reversed. Both are observable: upgrade to the revision before it, snapshot every
    table's schema, upgrade to head and confirm nothing existing changed while the two
    registry tables appeared, then downgrade back past the migration and confirm the tables
    are gone and the earlier schemas are untouched. A migration that cannot reverse leaves
    the tables behind; one that rewrites a live table changes a snapshot.

    Runs on SQLite in a temp file, so it needs no server: the JSONB type compiles to JSON
    there through the compiler registered in tests/conftest.py.
    """
    import sqlite3
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "scratch_migration.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file}")

    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))

    def schemas() -> dict:
        """Table name -> its columns, as (name, type, notnull, default, pk).

        Columns rather than raw DDL: SQLite rebuilds a table when a migration uses batch
        mode, so the stored CREATE statement changes even when the schema does not.
        """
        con = sqlite3.connect(db_file)
        try:
            tables = [
                r[0] for r in con.execute(
                    "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
                )
            ]
            return {
                t: [tuple(c[1:6]) for c in con.execute(f'pragma table_info("{t}")')]
                for t in tables
            }
        finally:
            con.close()

    command.upgrade(cfg, "b1c2d3e4f5a1")
    before = schemas()

    # Step through this one migration, not the rest of the chain: later migrations
    # legitimately alter other tables, and this test is about the registry migration.
    command.upgrade(cfg, "c1d2e3f4a5b6")
    after = schemas()
    assert {"apexsim_run_records", "apexsim_budget_records"} <= set(after), (
        "the migration did not create the run-registry tables"
    )
    for name, columns in before.items():
        assert after.get(name) == columns, f"the migration altered the pre-existing table {name}"

    command.downgrade(cfg, "b1c2d3e4f5a1")
    reverted = schemas()
    assert "apexsim_run_records" not in reverted and "apexsim_budget_records" not in reverted, (
        "downgrade past the migration left its tables behind"
    )
    assert reverted == before, "downgrade did not restore the pre-migration schema"

    command.upgrade(cfg, "head")
    assert {"apexsim_run_records", "apexsim_budget_records"} <= set(schemas()), (
        "the chain no longer reaches head after the downgrade, or lost the registry tables"
    )
