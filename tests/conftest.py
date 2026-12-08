"""
tests/conftest.py
Shared test fixtures.
"""
import sys
import os
import json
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
# Wave 8: clean-clone artifact gate.
#
# `data/` is gitignored, so a fresh clone has none of the phase 3/5 provenance
# artifacts those suites assert against. This gate converts exactly those
# failures — and only those, matched on a missing-fixture reason that names a
# data artifact — into a stated skip, and prints every converted test so the
# skip can never hide. A behavioural failure does not match and stays red.
# ─────────────────────────────────────────────────────────────────────────────
from collections import Counter as _Counter  # noqa: E402

from tests.artifacts import BINARY_RUNTIME, EXTERNAL_DATASET, classify as _classify_artifact  # noqa: E402
from tests.artifacts import is_integrity_guard as _is_integrity_guard  # noqa: E402

_ARTIFACT_SKIPS: list = []


def _guard_reason(nodeid: str, kind: str) -> str:
    """An integrity guard is never silenceable: say which reference is absent and stop."""
    return (
        f"integrity guard not silenceable: the reference artifact this guard checks is "
        f"absent ({_artifact_reason(kind)}). A guard whose purpose is to detect a frozen "
        f"file moving must fail here rather than skip. Node: {nodeid}"
    )


def _artifact_reason(kind: str) -> str:
    if kind == BINARY_RUNTIME:
        detail = "host binary missing (FMPy / terraform)"
    elif kind == EXTERNAL_DATASET:
        detail = "external dataset not in the repo (data/external/stanford_vw_golf_thunderhill_2023_11.csv, licence decision)"
    else:
        detail = "provenance JSON not in a clean clone; its producer script needs the external dataset or does not exist"
    return f"artifact gate [{kind}]: {detail}; see tests/ARTIFACTS.md"


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_make_collect_report(collector):
    outcome = yield
    report = outcome.get_result()
    if getattr(report, "failed", False):
        kind = _classify_artifact(str(report.longrepr))
        if kind and _is_integrity_guard(collector.nodeid):
            report.longrepr = (str(getattr(collector, "fspath", "")), 0, _guard_reason(collector.nodeid, kind))
            outcome.force_result(report)
        elif kind:
            _ARTIFACT_SKIPS.append((collector.nodeid, kind))
            report.outcome = "skipped"
            report.longrepr = (str(getattr(collector, "fspath", "")), 0, _artifact_reason(kind))
            outcome.force_result(report)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.skipped and "dataset not present in clean clone" in str(report.longrepr):
        _ARTIFACT_SKIPS.append((item.nodeid, "external_dataset"))
    if report.failed:
        kind = _classify_artifact(str(report.longrepr))
        if kind and _is_integrity_guard(item.nodeid):
            report.longrepr = (item.nodeid, None, _guard_reason(item.nodeid, kind))
            outcome.force_result(report)
        elif kind:
            _ARTIFACT_SKIPS.append((item.nodeid, kind))
            report.outcome = "skipped"
            report.longrepr = (item.nodeid, None, _artifact_reason(kind))
            outcome.force_result(report)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if not _ARTIFACT_SKIPS:
        return
    counts = _Counter(kind for _, kind in _ARTIFACT_SKIPS)
    terminalreporter.write_sep("=", "clean-clone artifact gate")
    for kind, count in sorted(counts.items()):
        terminalreporter.write_line(f"{kind}: {count} test(s) skipped — {_artifact_reason(kind)}")
    for nodeid, kind in _ARTIFACT_SKIPS:
        terminalreporter.write_line(f"  SKIP[{kind}] {nodeid}")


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

