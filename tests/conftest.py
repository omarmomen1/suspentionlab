"""
tests/conftest.py
Shared test fixtures.
"""
import sys
import os
import json
import pathlib
import pytest
from httpx import AsyncClient
from unittest.mock import patch, AsyncMock, MagicMock

# Cryptographically compliant test secrets before app import
if "JWT_KEYS" not in os.environ and "JWT_SECRET_KEY" not in os.environ:
    os.environ["JWT_KEYS"] = json.dumps({"v1": "9871239847192837491827349182739481723948712934871928374918273491"})
if "DECISION_HMAC_SECRET" not in os.environ:
    os.environ["DECISION_HMAC_SECRET"] = "8172938471928374918273948172394871293487192837491827349182736451"
if "STRIPE_WEBHOOK_SECRET" not in os.environ:
    os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_8172938471928374918273948172394871293487192837491827349182736451"
if "ED25519_AUTHORITY_PRIVATE_KEY_HEX" not in os.environ:
    os.environ["ED25519_AUTHORITY_PRIVATE_KEY_HEX"] = "4a" * 32
if "REDIS_URL" not in os.environ:
    os.environ["REDIS_URL"] = "redis://127.0.0.1:6379/0"

# Unit-test fixtures insert synthetic user/team ids (SQLite never enforced FKs).
# On Postgres CI, SL_TEST_RELAX_FK=1 disables FK triggers per connection for the
# unit suite only. FK integrity is still enforced by the migrations themselves.
# Tracked as debt in docs/oem_waves/wave-10-lint-debt.md.
if os.environ.get("SL_TEST_RELAX_FK") == "1":
    try:
        from sqlalchemy import event as _sa_event
        from suspensionlab.backend.database.core import engine as _sl_engine
        if "postgresql" in str(_sl_engine.url):
            @_sa_event.listens_for(_sl_engine.sync_engine, "connect")
            def _relax_fk(dbapi_connection, connection_record):
                cur = dbapi_connection.cursor()
                cur.execute("SET session_replication_role = replica")
                cur.close()
    except Exception:  # pragma: no cover
        pass

# Mitigate C parser heap memory exhaustion for large scientific datasets (17MB telemetry)
try:
    import pandas as pd
    _orig_read_csv = pd.read_csv
    _dataset_cache = {}

    def _caching_read_csv(filepath_or_buffer, *args, **kwargs):
        fp_str = str(filepath_or_buffer) if isinstance(filepath_or_buffer, (str, os.PathLike)) else ""
        if "stanford_vw_golf_thunderhill_2023_11.csv" in fp_str:
            cache_key = (fp_str, kwargs.get("comment"), kwargs.get("nrows"))
            if cache_key not in _dataset_cache:
                _dataset_cache[cache_key] = _orig_read_csv(filepath_or_buffer, *args, **kwargs)
            return _dataset_cache[cache_key].copy()
        return _orig_read_csv(filepath_or_buffer, *args, **kwargs)

    pd.read_csv = _caching_read_csv
except ImportError:
    pass

# Ensure xdist workers do not collide on default SQLite file
_worker_id = os.environ.get("PYTEST_XDIST_WORKER")
if _worker_id and "DATABASE_URL" not in os.environ:
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///./data/test_{_worker_id}.db"

# Ensure local worktree src is strictly prioritized on path for all tests
src_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path = [p for p in sys.path if not p.rstrip("/\\").endswith("src")]
sys.path.insert(0, src_path)

@pytest.fixture(autouse=True)
def reset_authority_key_cache():
    """Reset Ed25519 authority key cache to prevent inter-test key leakage."""
    if "suspensionlab.backend.services.report_service" in sys.modules:
        try:
            from suspensionlab.backend.services.report_service import reset_authority_keypair_cache
            reset_authority_keypair_cache()
        except Exception:
            pass
    yield
    if "suspensionlab.backend.services.report_service" in sys.modules:
        try:
            from suspensionlab.backend.services.report_service import reset_authority_keypair_cache
            reset_authority_keypair_cache()
        except Exception:
            pass

@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session", autouse=True)
def ensure_default_db_schema():
    """Create the default database schema up front.

    Many suites write through the app's global SessionLocal (the default
    database) instead of the isolated db_engine fixture, and previously only
    passed because an earlier test in the same run happened to create the
    tables. Running any of those files alone errored with "no such table".
    Creating the schema once per session makes every subset of the suite
    order-independent. create_all is a no-op when the tables already exist.
    """
    import asyncio
    import suspensionlab.backend.database.models  # noqa: F401  (register all models)
    from suspensionlab.backend.database.core import engine, Base

    url = str(engine.url)
    if url.startswith("sqlite"):
        from sqlalchemy.engine.url import make_url
        db_path = make_url(url).database
        if db_path and db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    async def _create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        # asyncio.run closes this loop on return; do not leave a pooled asyncpg
        # connection bound to it for the first test to check out.
        await engine.dispose()

    asyncio.run(_create())
    yield

@pytest.fixture(autouse=True)
def bypass_rate_limiter(request):
    node_str = f"{request.node.name} {request.node.nodeid}".lower()
    if "rate_limit" in node_str or "security" in node_str or "rate_limit" in request.keywords or "security" in request.keywords:
        yield None
        return
    with patch("suspensionlab.backend.security.rate_limit.RateLimiter.__call__", autospec=True) as mock:
        mock.return_value = True
        yield mock

@pytest.fixture(autouse=True)
def mock_redis():
    with patch("suspensionlab.backend.core.redis_client.get_async_redis_conn") as mock_get:
        _store = {}
        mock = MagicMock()
        mock_get.return_value = mock
        pipeline_mock = MagicMock()
        pipeline_mock.execute = AsyncMock()
        mock.pipeline.return_value = pipeline_mock
        
        async def _mock_get(k):
            return _store.get(k)

        async def _mock_set(k, v, **kw):
            if kw.get("nx") and k in _store:
                return False
            _store[k] = v.encode() if isinstance(v, str) else v
            return True

        async def _mock_setex(k, ttl, v):
            _store[k] = v.encode() if isinstance(v, str) else v
            return True

        mock.get = AsyncMock(side_effect=_mock_get)
        mock.set = AsyncMock(side_effect=_mock_set)
        mock.setex = AsyncMock(side_effect=_mock_setex)
        mock.incr = AsyncMock(return_value=1)
        mock.decr = AsyncMock(return_value=0)
        mock.expire = AsyncMock(return_value=True)
        mock.zcard = AsyncMock(return_value=0)
        mock.zrange = AsyncMock(return_value=[])
        mock.aclose = AsyncMock()
        mock.lock.return_value.__aenter__ = AsyncMock()
        mock.lock.return_value.__aexit__ = AsyncMock()
        
        sync_mock = MagicMock()
        sync_mock.get.side_effect = lambda k: _store.get(k)
        sync_mock.ping.return_value = True
        sync_mock.exists.side_effect = lambda *ks: sum(1 for k in ks if k in _store)

        def _sync_set(k, v, nx=False, px=None, ex=None, **kw):
            # Mirror Redis SET NX semantics: return None when NX and key exists
            if nx and k in _store:
                return None
            _store[k] = v.encode() if isinstance(v, str) else v
            return True

        sync_mock.set.side_effect = _sync_set
        
        with patch("redis.asyncio.from_url", return_value=mock), \
             patch("redis.Redis.from_url", return_value=sync_mock):
            yield mock

@pytest.fixture(autouse=True)
def mock_stripe_env():
    yield

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from suspensionlab.backend.database.core import Base, get_db_dependency
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON

@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

@pytest.fixture(scope="session")
def postgres_container():
    try:
        from testcontainers.postgres import PostgresContainer
        with PostgresContainer("postgres:16-alpine", driver="asyncpg") as postgres:
            yield postgres
    except ImportError:
        # Fallback if testcontainers is not installed locally
        yield None

@pytest.fixture
async def db_engine(postgres_container):
    # Import all models here to ensure they are registered with Base.metadata
    import suspensionlab.backend.database.models  # noqa: F401

    if postgres_container:
        db_url = postgres_container.get_connection_url()
        engine = create_async_engine(db_url, echo=False)
    else:
        from sqlalchemy.pool import StaticPool
        db_url = "sqlite+aiosqlite:///:memory:"
        engine = create_async_engine(
            db_url,
            echo=False,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        from sqlalchemy import event
        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest.fixture
async def db_session(db_engine):
    TestingSessionLocal = async_sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=db_engine, class_=AsyncSession)
    async with TestingSessionLocal() as session:
        yield session

@pytest.fixture
async def pg_session():
    """A session on the configured database, skipped unless it is PostgreSQL.

    The Evidence Graph suites used to build their own in-memory SQLite engine.
    SQLite applies type affinity, so it silently coerces an integer/varchar
    comparison that PostgreSQL rejects at parse time - the defect that took the
    traversal endpoint down in production on 2026-12-08 (see
    tests/test_evidence_graph_integer_key_resolution.py). Those suites now run
    against DATABASE_URL, which is PostgreSQL in CI, and state the reason when
    it is not. Each test runs inside a transaction that is rolled back, so the
    seeded rows never survive the test that made them.
    """
    from suspensionlab.backend.database.core import engine

    if not str(engine.url).startswith("postgresql"):
        pytest.skip(
            "requires PostgreSQL: this suite exists to catch an integer/varchar "
            f"mismatch that SQLite coerces away; DATABASE_URL is {engine.url.drivername}"
        )

    async with engine.connect() as conn:
        transaction = await conn.begin()
        session = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


from httpx import AsyncClient, ASGITransport

@pytest.fixture
def app_instance():
    from suspensionlab.backend.api.main import app
    return app

@pytest.fixture
async def client(db_session, app_instance):
    from suspensionlab.backend.database.core import get_db_dependency
    async def override_get_db():
        yield db_session
    app_instance.dependency_overrides[get_db_dependency] = override_get_db
    
    async with AsyncClient(transport=ASGITransport(app=app_instance), base_url="http://test") as ac:
        yield ac
    
    app_instance.dependency_overrides.pop(get_db_dependency, None)

@pytest.fixture
def mock_user():
    from suspensionlab.backend.security.auth import UserContext
    return UserContext(
        user_id="00000000-0000-0000-0000-000000000000",
        plan="pro",
        email="test@suspensionlab.pro",
        name="Test User",
        onboarding_complete=True,
        team_id=None
    )

@pytest.fixture(autouse=True)
def clean_dependency_overrides():
    """Ensure no test leaks global FastAPI dependency overrides into subsequent tests."""
    yield
    if "suspensionlab.backend.api.main" in sys.modules:
        from suspensionlab.backend.api.main import app
        app.dependency_overrides.clear()


@pytest.fixture
async def authenticated_client(client, mock_user, app_instance):
    from suspensionlab.backend.security.auth import verify_api_key
    app_instance.dependency_overrides[verify_api_key] = lambda: mock_user
    with patch("suspensionlab.backend.api.routes.billing_routes._get_user_id_from_request", return_value="00000000-0000-0000-0000-000000000000"):
        yield client
    app_instance.dependency_overrides.pop(verify_api_key, None)


# ─────────────────────────────────────────────────────────────────────────────
# The clean-clone artifact gate (clean-clone artifact gate).
#
# `data/` is gitignored, so a fresh clone lacks the phase 3/5 artifacts many guards read.
# A failure becomes a named skip ONLY when `tests.artifacts.judge` says so: the message must name
# an artifact, every named artifact must be absent on disk, and every one must be on the declared
# list in tests/unproven_artifacts.json. An artifact that exists, or one nobody declared, leaves
# the failure red.
#
# The tally rides on each skipped report (user_properties), not in a per-process list, so the
# controller sees every worker's skips: the summary and the budget check work under pytest-xdist.
# On a full run the exact set of unproven guards must equal the pinned set in the ledger.
# ─────────────────────────────────────────────────────────────────────────────
import json as _json  # noqa: E402

from tests.artifacts import BINARY_RUNTIME, LICENSED, judge as _judge_artifact, load_ledger as _load_ledger  # noqa: E402

_GATE_KEY = "artifact_gate"
_SELF_SKIPS = (
    "dataset not present in clean clone",
    "Authentic Stanford dataset not found",
    "stanford_vw_golf_thunderhill_2023_11.csv is not in a clean clone",
)


def _artifact_reason(kind: str, why: str = "") -> str:
    if kind == BINARY_RUNTIME:
        detail = "host binary missing (FMPy / terraform)"
    elif why == LICENSED:
        detail = "needs the licensed dataset data/external/stanford_vw_golf_thunderhill_2023_11.csv, which is not in the repo"
    else:
        detail = "reference artifact is declared unprovable: no producer script exists in the repo"
    return f"unproven [{kind}/{why or 'binary'}]: {detail}; see tests/ARTIFACTS.md"


def _mark(report, nodeid, kind, why):
    report.user_properties.append((_GATE_KEY, _json.dumps([nodeid, kind, why])))
    report.outcome = "skipped"
    report.longrepr = (nodeid, None, _artifact_reason(kind, why))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_make_collect_report(collector):
    outcome = yield
    report = outcome.get_result()
    if getattr(report, "failed", False):
        verdict = _judge_artifact(str(report.longrepr))
        if verdict:
            if not hasattr(report, "user_properties"):
                report.user_properties = []
            _mark(report, collector.nodeid, *verdict)
            report.longrepr = (str(getattr(collector, "fspath", "")), 0, _artifact_reason(*verdict))
            outcome.force_result(report)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.skipped and any(m in str(report.longrepr) for m in _SELF_SKIPS):
        report.user_properties.append((_GATE_KEY, _json.dumps([item.nodeid, "external_dataset", LICENSED])))
    elif report.failed:
        verdict = _judge_artifact(str(report.longrepr))
        if verdict:
            _mark(report, item.nodeid, *verdict)
            outcome.force_result(report)


def _gate_entries(terminalreporter) -> list:
    seen = {}
    for key in ("skipped", "error", "failed"):
        for rep in terminalreporter.stats.get(key, []):
            for name, value in getattr(rep, "user_properties", []) or []:
                if name == _GATE_KEY:
                    nodeid, kind, why = _json.loads(value)
                    seen[nodeid] = (kind, why)
    return sorted((n, k, w) for n, (k, w) in seen.items())


def _is_full_run(config) -> bool:
    opt = config.option
    if getattr(opt, "keyword", "") or getattr(opt, "markexpr", "") or getattr(opt, "deselect", None):
        return False
    if getattr(opt, "lf", False) or getattr(opt, "failedfirst", False) or getattr(opt, "collectonly", False):
        return False
    if getattr(opt, "maxfail", 0):
        return False
    args = [str(pathlib.Path(a).resolve()) for a in config.args]
    return not args or args == [str((config.rootpath / "tests").resolve())]


def _is_xdist_controller(config) -> bool:
    return bool(getattr(config.option, "numprocesses", None)) or getattr(config.option, "dist", "no") != "no"


def _gate_verdict(config, entries) -> dict:
    ledger = _load_ledger()
    pinned = set(ledger["unproven_guards"])
    got = {n for n, _, _ in entries}
    if _is_xdist_controller(config):
        # xdist workers collect; the controller never sees module-level (collection) skips.
        pinned = {n for n in pinned if "::" in n}
        got = {n for n in got if "::" in n}
    licensed = sum(1 for _, k, w in entries if w == LICENSED)
    return {
        "total": len(entries),
        "licensed": licensed,
        "binary": sum(1 for _, k, _ in entries if k == BINARY_RUNTIME),
        "budget": ledger["budget"],
        "new": sorted(got - pinned),
        "gone": sorted(pinned - got),
        "full": _is_full_run(config),
    }


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if hasattr(config, "workerinput"):  # an xdist worker: the controller owns the verdict
        return
    tr = config.pluginmanager.get_plugin("terminalreporter")
    if tr is None:
        return
    entries = _gate_entries(tr)
    v = _gate_verdict(config, entries)
    config._artifact_gate_verdict = v
    config._artifact_gate_entries = entries
    # A guard that becomes unproven and is not in the pinned set is a breach on any run: a subset
    # run cannot see the whole suite, but it can still see a new guard. Losing a pinned guard, or
    # exceeding the recorded budget, is only judged on a full run, where the whole set is visible.
    breach = bool(v["new"]) or (v["full"] and (v["gone"] or v["total"] > v["budget"]["unproven_guards"]))
    if breach and session.exitstatus == 0:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    v = getattr(config, "_artifact_gate_verdict", None)
    if v is None:
        return
    terminalreporter.write_sep("=", "artifact gate")
    scope = "" if v["full"] else " (partial run: only new unproven guards are judged)"
    ceiling = v["budget"]["unproven_guards"]
    terminalreporter.write_line(
        f"artifact gate: {v['total']} guards unproven, {v['licensed']} of them because the licensed "
        f"Stanford dataset is absent{scope}"
    )
    if v["full"]:
        terminalreporter.write_line(f"  ceiling: {v['total']} unproven against a ceiling of {ceiling} (tests/ARTIFACTS.md)")
    else:
        terminalreporter.write_line(
            f"  ceiling not checked: this was a partial run, so the whole unproven set was not visible "
            f"({v['total']} seen here, ceiling {ceiling}). Only new unproven guards are judged."
        )
    for n in v["new"]:
        terminalreporter.write_line(f"  BUDGET BREACH, unproven guard not in tests/unproven_artifacts.json: {n}")
    if v["full"]:
        # The ledger is regenerated from this line, never typed: a full run's observed set, one
        # [nodeid, kind, why] triple each. It rides in the summary so a clean-runner full run is
        # the only thing needed to rebuild tests/unproven_artifacts.json.
        terminalreporter.write_line(
            "artifact gate observed set: " + _json.dumps(getattr(config, "_artifact_gate_entries", []))
        )
    if v["full"]:
        for n in v["gone"]:
            terminalreporter.write_line(f"  BUDGET RATCHET, pinned guard no longer unproven (remove it from the ledger): {n}")
        if v["total"] > v["budget"]["unproven_guards"]:
            terminalreporter.write_line(f"  BUDGET BREACH: {v['total']} unproven exceeds the ceiling of {ceiling} stated in tests/ARTIFACTS.md")


@pytest.fixture(autouse=True)
async def _dispose_shared_engine_between_tests():
    """asyncpg connections are bound to the event loop that opened them.
    The app uses one module-level engine while pytest-asyncio gives each test a
    fresh loop, so pooled connections must not leak across tests."""
    yield
    try:
        from suspensionlab.backend.database.core import engine as _e
        if "asyncpg" in str(_e.url):
            await _e.dispose()
    except Exception:
        pass

