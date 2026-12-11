"""Wave 53: audit_logs is append-only on PostgreSQL, and deleting an organization neither breaks nor changes it.

Needs a PostgreSQL server that lets us CREATE DATABASE. URL from SL_TEST_PG_ADMIN_URL, else DATABASE_URL
(CI sets a postgres one). Skipped, loudly, when none is reachable. Builds a throwaway database with the real
migrations (alembic upgrade head), exactly like deploy-production.yml does on Neon.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

psycopg2 = pytest.importorskip("psycopg2")
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]


def _admin_url():
    raw = os.environ.get("SL_TEST_PG_ADMIN_URL") or os.environ.get("DATABASE_URL") or ""
    if not raw.startswith("postgres"):
        return None
    return make_url(raw)


def _connect(url, dbname):
    q = dict(url.query)
    return psycopg2.connect(host=q.get("host") or url.host, port=url.port, user=url.username,
                            password=url.password, dbname=dbname)


@pytest.fixture(scope="module")
def migrated_db():
    url = _admin_url()
    if url is None:
        pytest.skip("no PostgreSQL URL (SL_TEST_PG_ADMIN_URL / DATABASE_URL)")
    name = "wave53_" + uuid.uuid4().hex[:8]
    try:
        admin = _connect(url, url.database or "postgres")
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"PostgreSQL not reachable: {exc}")
    admin.autocommit = True
    admin.cursor().execute(f'CREATE DATABASE "{name}"')
    new_url = url.set(database=name)
    env = dict(os.environ, DATABASE_URL=new_url.render_as_string(hide_password=False),
               PYTHONPATH=str(ROOT / "src"))

    def alembic(*args):
        r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]

    alembic("upgrade", "head")
    try:
        yield url, name, alembic
    finally:
        admin.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()


def _fresh(url, name):
    conn = _connect(url, name)
    conn.autocommit = True
    return conn


def _seed(cur):
    org, row = str(uuid.uuid4()), str(uuid.uuid4())
    cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Acme', %s)", (org, "acme-" + org[:8]))
    cur.execute("INSERT INTO audit_logs (id, event, timestamp, organization_id) VALUES (%s, 'LOGIN_SUCCESS', now(), %s)",
                (row, org))
    return org, row


def _snapshot(cur, row):
    cur.execute("SELECT row_to_json(a)::text FROM audit_logs a WHERE id = %s", (row,))
    r = cur.fetchone()
    return r[0] if r else None


def test_single_alembic_head():
    from tests._alembic_topology import single_head
    # Was pinned to "f1a2b3c4d5e6", the head at the time, and went stale silently because this
    # module skips without Postgres. The head is what alembic reports, not a literal here.
    single_head()

def test_update_delete_truncate_are_rejected(migrated_db):
    url, name, _ = migrated_db
    conn = _fresh(url, name)
    cur = conn.cursor()
    org, row = _seed(cur)
    before = _snapshot(cur, row)
    for stmt in ("UPDATE audit_logs SET event = 'TAMPERED' WHERE id = %s",
                 "UPDATE audit_logs SET organization_id = NULL WHERE id = %s",
                 "DELETE FROM audit_logs WHERE id = %s"):
        with pytest.raises(psycopg2.Error) as err:
            cur.execute(stmt, (row,))
        assert "append-only" in str(err.value)
    with pytest.raises(psycopg2.Error) as err:
        cur.execute("TRUNCATE audit_logs")
    assert "append-only" in str(err.value)
    assert _snapshot(cur, row) == before
    conn.close()


def test_inserts_still_work(migrated_db):
    url, name, _ = migrated_db
    conn = _fresh(url, name)
    cur = conn.cursor()
    _, row = _seed(cur)
    assert _snapshot(cur, row) is not None
    conn.close()


def test_org_deletion_neither_breaks_nor_mutates_ledger(migrated_db):
    url, name, _ = migrated_db
    conn = _fresh(url, name)
    cur = conn.cursor()
    org, row = _seed(cur)
    before = _snapshot(cur, row)
    cur.execute("DELETE FROM organizations WHERE id = %s", (org,))  # must not raise
    cur.execute("SELECT count(*) FROM organizations WHERE id = %s", (org,))
    assert cur.fetchone()[0] == 0
    after = _snapshot(cur, row)
    assert after == before, "ledger row changed when its organization was deleted"
    assert org in after
    conn.close()


TRIGGER_PARENT = "c1d2e3f4a5b6"  # the revision just before audit_logs_append_only (d2e3f4a5b6c7)


def _trigger_count(url, name):
    conn = _fresh(url, name)
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM pg_trigger WHERE tgrelid = 'audit_logs'::regclass AND NOT tgisinternal")
    n = cur.fetchone()[0]
    conn.close()
    return n


def test_downgrade_then_upgrade_roundtrip(migrated_db):
    url, name, alembic = migrated_db
    # This used to say `downgrade -1` and expect zero triggers, which was true when the
    # append-only migration was head. It has not been head for a long time (head is
    # f7a8b9c0d1e2), so a one-step downgrade reverts an unrelated later revision and correctly
    # leaves the ledger's triggers in place - the assertion was measuring the head's position,
    # not the migration's reversibility. The roundtrip has to start from the trigger migration
    # itself: downgrade to its parent, then back up.
    assert _trigger_count(url, name) == 2, "a migrated database must have both append-only triggers"

    alembic("downgrade", TRIGGER_PARENT)
    assert _trigger_count(url, name) == 0, "the downgrade left append-only triggers on the ledger"

    alembic("upgrade", "head")
    assert _trigger_count(url, name) == 2, "the upgrade did not restore both append-only triggers"

    # Twice, because a leftover would show as 4 and a growing count would show as 6: the
    # ledger's protection must not accumulate triggers on every deploy.
    alembic("downgrade", TRIGGER_PARENT)
    alembic("upgrade", "head")
    assert _trigger_count(url, name) == 2, "the second roundtrip changed the trigger count"



def test_audit_outbox_has_no_organization_fk_in_the_database(migrated_db):
    """Hygiene PR: the database matches the ORM (no organizations FK on audit_outbox)."""
    url, name, _ = migrated_db
    conn = _fresh(url, name)
    cur = conn.cursor()
    cur.execute(
        "SELECT count(*) FROM information_schema.table_constraints tc "
        "JOIN information_schema.constraint_column_usage ccu ON tc.constraint_name = ccu.constraint_name "
        "WHERE tc.table_name = 'audit_outbox' AND tc.constraint_type = 'FOREIGN KEY' "
        "AND ccu.table_name = 'organizations'")
    assert cur.fetchone()[0] == 0
