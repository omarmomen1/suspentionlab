import time
import os
from fastapi import FastAPI, Depends, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from suspensionlab.backend.core.errors import AppError
from opentelemetry import trace
from sqlalchemy import text
import uuid as uuid_module
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from suspensionlab.backend.observability import setup_opentelemetry, API_REQUESTS_TOTAL, API_REQUEST_DURATION, generate_latest

# ── Sentry (silent no-op if SENTRY_DSN is not set) ───────────────────────────
_sentry_dsn = os.environ.get("SENTRY_DSN", "")
_env_raw = os.environ.get("ENVIRONMENT")
_env = (_env_raw or "DEV").strip().upper()

if _sentry_dsn:
    try:
        import sentry_sdk
        sentry_sdk.init(
            dsn=_sentry_dsn,
            traces_sample_rate=0.1,
            profiles_sample_rate=0.1,
        )
    except ImportError:
        pass

# Initialize OpenTelemetry
setup_opentelemetry()
from suspensionlab.backend.database.core import engine
from suspensionlab.backend.api.routes import simulate, optimize, analytics, users, jobs
from suspensionlab.backend.config import settings
from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.backend.security.rate_limit import RateLimiter
from suspensionlab.backend.core.compute_governance import inline_compute_guard
from suspensionlab.backend.api.routes.solver_gate import solver_gate
from suspensionlab.backend.security.logging_config import logging_middleware

from contextlib import asynccontextmanager
from suspensionlab.backend.core.redis_client import init_async_redis, close_async_redis

is_prod_or_trial = _env in ("PROD", "TRIAL")

#: Additive drift a boot repairs on the tables older deploys created without them.
#: create_all never alters an existing table, so a vehicle_profiles table created by an
#: older deploy lacks later columns (team_id/version/parent_id/deleted_at) and every
#: /profiles query then 500s with UndefinedColumn. ADD COLUMN IF NOT EXISTS is idempotent
#: and a no-op on a current schema.
SCHEMA_DRIFT_STATEMENTS = (
    "ALTER TABLE vehicle_profiles ADD COLUMN IF NOT EXISTS team_id UUID",
    "ALTER TABLE vehicle_profiles ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE vehicle_profiles ADD COLUMN IF NOT EXISTS parent_id UUID",
    "ALTER TABLE vehicle_profiles ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS plan_source VARCHAR(32)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS billing_last_event_created BIGINT",
)


async def initialise_schema() -> None:
    """Create missing tables and repair additive drift, with both waits bounded.

    A boot must not wait on a table lock for ever. On 11 Dec the deploy of f244b4a3 sat at
    "Waiting for application startup" until Render's port scan timed out, because ADD COLUMN
    needs ACCESS EXCLUSIVE on `users` and the engine sets no lock timeout, so the ALTER waited
    with no ceiling and no error. SET LOCAL scopes both bounds to this transaction only.

    Raises rather than continuing: an app that starts against a schema it failed to create is
    worse than a deploy that refuses to start, and the previous container keeps serving.
    """
    from suspensionlab.backend.database.core import engine, Base
    from sqlalchemy import text as _sql

    async with engine.begin() as conn:
        await conn.execute(_sql("SET LOCAL lock_timeout = '5s'"))
        await conn.execute(_sql("SET LOCAL statement_timeout = '60s'"))
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "postgresql":
            for statement in SCHEMA_DRIFT_STATEMENTS:
                await conn.execute(_sql(statement))


#: Boot clock. A free instance starts from zero on every spin-up, and uvicorn binds its
#: port only after this lifespan finishes, so the phases below are the whole of what a
#: cold visitor waits for once Render has started the container. One BOOT_TIMING line
#: per boot names the phase that cost the seconds, so a slow cold start is measured
#: rather than inferred.
_BOOT_T0 = time.monotonic()


@asynccontextmanager
async def lifespan(app: FastAPI):
    boot_marks: list = []

    def _mark(name: str) -> None:
        boot_marks.append([name, round(time.monotonic() - _BOOT_T0, 3)])

    # SECURITY GATE: refuse to boot in PROD or TRIAL with missing/weak cryptographic secrets.
    from suspensionlab.backend.config import validate_prod_secrets
    validate_prod_secrets()
    _mark("secrets")

    # Database migrations are now handled by Alembic in deployment pipelines (Phase 2 Architecture)
    from suspensionlab.backend.observability import validate_alerting_configuration
    import logging
    alert_status = validate_alerting_configuration()
    _mark("alerting")
    await init_async_redis()
    _mark("redis")

    if _env_raw is None:
        import logging as _logging
        _logging.getLogger(__name__).warning(
            "ENVIRONMENT is not set; assuming %s for non-security behaviour. Demo account "
            "seeding is refused until ENVIRONMENT is set explicitly.", _env,
        )
    
    # Auto-seed development demo users ONLY when ENVIRONMENT is explicitly development.
    # An unset ENVIRONMENT is not treated as DEV here: that assumption let a deploy that
    # forgot the variable seed the demo admin account. seed_demo_users() also refuses.
    if _env_raw is not None and _env in ("DEV", "DEVELOPMENT", "TEST", "LOCAL"):
        try:
            from suspensionlab.backend.database.seed import seed_demo_users
            await seed_demo_users()
        except Exception as e:
            logging.warning("Demo user seeding warning: %s", e)
    else:
        try:
            await initialise_schema()
        except Exception:
            # A deploy that cannot migrate says so and stops here, so Render keeps the previous
            # container serving instead of routing to one that never finished starting. The
            # statement that waited is in the traceback; the timeout is what makes it arrive.
            logging.getLogger(__name__).error(
                "Schema initialisation failed during startup; refusing to finish starting.", exc_info=True
            )
            raise

    # Every instance runs a bounded fixed-input native check after initialization.
    _mark("schema")

    # Observe by default. Fail-closed startup is a deliberate operator choice.
    from suspensionlab.backend.services.physics_deploy_check import bounded_check, require_if_enabled
    import asyncio
    import json
    app.state.physics_deploy_report = await asyncio.to_thread(bounded_check)
    logging.getLogger(__name__).warning(
        "PHYSICS_DEPLOY_CHECK %s", json.dumps(app.state.physics_deploy_report, allow_nan=False),
    )
    require_if_enabled(app.state.physics_deploy_report)
    _mark("physics_check")

    # Warm the trial evaluation seed off the request path. Every trial is seeded
    # from the same fixed dataset, so the two KPI solves behind
    # POST /trials/register - which takes no session - are computed once here
    # instead of per unauthenticated request.
    async def _warm_trial_seed():
        try:
            from suspensionlab.backend.services.trial_service import TrialService

            await TrialService.warm_evaluation_seed()
        except Exception as exc:  # a cold memo still computes correctly on first use
            logging.getLogger(__name__).warning("Trial evaluation seed warm-up failed: %s", exc)

    app.state.trial_seed_warm_task = asyncio.create_task(_warm_trial_seed())

    # The one line that answers "why was the cold start slow" on the next boot.
    logging.getLogger(__name__).warning(
        "BOOT_TIMING %s",
        json.dumps({"phases": boot_marks, "total": round(time.monotonic() - _BOOT_T0, 3)}),
    )

    yield

    warm_task = getattr(app.state, "trial_seed_warm_task", None)
    if warm_task is not None and not warm_task.done():
        warm_task.cancel()
    await close_async_redis()


app = FastAPI(
    title="SuspensionLab API",
    lifespan=lifespan,
    docs_url=None if is_prod_or_trial else "/docs",
    redoc_url=None if is_prod_or_trial else "/redoc",
    openapi_url=None if is_prod_or_trial else "/openapi.json",
)

# NOTE: Models are imported inside lifespan() above for table creation.
# No redundant module-level imports needed here.

from suspensionlab.backend.security.idempotency import IdempotencyMiddleware
from suspensionlab.backend.api.middleware import (
    request_id_middleware,
    prometheus_middleware,
    security_headers_middleware,
    payload_size_limit_middleware,
    BodySizeLimitASGI,
)

from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
app.add_middleware(
    ProxyHeadersMiddleware,
    trusted_hosts=settings.trusted_proxy_hosts_list,
)

_frontend_url = (os.environ.get("FRONTEND_URL") or "").strip()
_cors_origins = list(settings.allow_origins_list)
if _frontend_url and _frontend_url not in _cors_origins:
    _cors_origins.append(_frontend_url)
# Pass B: extra production/preview origins are opt-in and explicit (comma-separated),
# e.g. CORS_EXTRA_ORIGINS="https://suspensionlab-studio.vercel.app,https://preview-abc.vercel.app".
_extra_origins = (os.environ.get("CORS_EXTRA_ORIGINS") or "").strip()
for _o in [o.strip() for o in _extra_origins.split(",") if o.strip()]:
    if _o not in _cors_origins:
        _cors_origins.append(_o)

# Pass B: no allow_origin_regex. The old `suspensionlab-*.vercel.app` regex let
# ANY Vercel project with a matching name send credentialed requests. Only the
# explicitly configured origins above are trusted with credentials.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # The handling routes name the run they charged in this header. A browser cannot
    # read a custom response header unless it is listed here, and the page needs the id
    # to keep the rest of the action on the same run instead of paying again.
    expose_headers=["X-Run-Id"],
)

async def block_docs_middleware(request: Request, call_next):
    env = os.environ.get("ENVIRONMENT", "DEV")
    if env in ("PROD", "TRIAL"):
        path = request.url.path
        if path in ("/docs", "/redoc", "/openapi.json") or path.startswith("/docs/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
    return await call_next(request)

app.add_middleware(BaseHTTPMiddleware, dispatch=block_docs_middleware)
app.add_middleware(BaseHTTPMiddleware, dispatch=prometheus_middleware)
app.add_middleware(IdempotencyMiddleware)
app.add_middleware(BaseHTTPMiddleware, dispatch=logging_middleware)
app.add_middleware(BaseHTTPMiddleware, dispatch=security_headers_middleware)
app.add_middleware(BaseHTTPMiddleware, dispatch=payload_size_limit_middleware)
app.add_middleware(BodySizeLimitASGI)
app.add_middleware(BaseHTTPMiddleware, dispatch=request_id_middleware)


from suspensionlab.backend.api.exceptions import register_exception_handlers
register_exception_handlers(app)

# Auto-instrument FastAPI routes for OpenTelemetry Tracing
FastAPIInstrumentor.instrument_app(app)

# Production CORS hardening — already added above as outermost middleware.

# Protect routes with API key
protected = [Depends(verify_api_key)]
app.include_router(simulate.router, prefix="/api/v1", dependencies=[Depends(verify_api_key), Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(simulate.router, dependencies=[Depends(verify_api_key), Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(analytics.router, prefix="/api/v1", dependencies=[Depends(inline_compute_guard), Depends(solver_gate), Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(jobs.router, prefix="/api/v1", dependencies=protected)
app.include_router(jobs.router, dependencies=protected)
from suspensionlab.backend.api.routes import profiles
app.include_router(profiles.router, prefix="/api/v1", dependencies=protected)
app.include_router(profiles.router, dependencies=protected)

# --- New Commercial Routes ---
from suspensionlab.backend.api.routes.auth_routes import router as auth_router
app.include_router(
    auth_router,
    prefix="/api/v1",
)
app.include_router(
    auth_router,
)

from suspensionlab.backend.api.routes.billing_routes import router as stripe_billing_router
from suspensionlab.backend.api.routes.gumroad_routes import router as gumroad_billing_router
from suspensionlab.backend.api.routes.session_routes import router as session_router
from suspensionlab.backend.api.routes.device_sessions_routes import router as device_session_router
app.include_router(stripe_billing_router, prefix="/api/v1")
app.include_router(gumroad_billing_router, prefix="/api/v1")
app.include_router(gumroad_billing_router)
app.include_router(session_router, prefix="/api/v1")
app.include_router(device_session_router, prefix="/api/v1")


from suspensionlab.backend.api.routes.api_key_routes import router as api_key_router
app.include_router(api_key_router, prefix="/api/v1", dependencies=protected)

from suspensionlab.backend.api.routes.export_routes import router as export_router
app.include_router(export_router, prefix="/api/v1", dependencies=[*protected, Depends(solver_gate)])
app.include_router(export_router, dependencies=[*protected, Depends(solver_gate)])

from suspensionlab.backend.api.routes.report_routes import router as report_router
app.include_router(report_router, prefix="/api/v1", dependencies=protected)
app.include_router(report_router, dependencies=protected)

from suspensionlab.backend.api.websockets import router as websockets_router
app.include_router(websockets_router, prefix="/api/v1")

from suspensionlab.backend.api.routes.audit_routes import router as audit_router
app.include_router(audit_router, prefix="/api/v1", dependencies=protected)
app.include_router(audit_router, dependencies=protected)

from suspensionlab.backend.api.routes.teams_routes import router as teams_router
from suspensionlab.shared.models import PlanTier
app.include_router(teams_router, prefix="/api/v1", dependencies=protected)

from suspensionlab.backend.api.routes.lap_sim_routes import router as lap_sim_router
app.include_router(lap_sim_router, prefix="/api/v1")
app.include_router(lap_sim_router)

from suspensionlab.backend.api.routes.kinematics_routes import router as kinematics_router
app.include_router(kinematics_router, prefix="/api/v1", dependencies=[Depends(inline_compute_guard), Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(kinematics_router, dependencies=[Depends(inline_compute_guard), Depends(RateLimiter("rate_limit_simulate"))])

from suspensionlab.backend.api.routes.vehicle_intelligence_routes import router as intelligence_router
app.include_router(intelligence_router, prefix="/api/v1", dependencies=[*protected, Depends(solver_gate)])
app.include_router(intelligence_router, dependencies=[*protected, Depends(solver_gate)])

from suspensionlab.backend.api.routes.telemetry_routes import router as telemetry_router
app.include_router(telemetry_router, prefix="/api/v1")  # WebSocket endpoint has its own connection manager
app.include_router(telemetry_router)

# --- Observability Endpoints ---

# Protect optimizer with API key AND Rate Limiter
app.include_router(optimize.router, prefix="/api/v1", dependencies=[Depends(verify_api_key), Depends(RateLimiter("rate_limit_optimize"))])
app.include_router(optimize.router, dependencies=[Depends(verify_api_key), Depends(RateLimiter("rate_limit_optimize"))])

# --- Sensitivity Analysis (Revolutionary Feature) ---
from suspensionlab.backend.api.routes.sensitivity import router as sensitivity_router
app.include_router(
    sensitivity_router,
    prefix="/api/v1",
    dependencies=[Depends(verify_api_key), Depends(solver_gate), Depends(RateLimiter("rate_limit_simulate"))],
)
app.include_router(
    sensitivity_router,
    dependencies=[Depends(verify_api_key), Depends(solver_gate), Depends(RateLimiter("rate_limit_simulate"))],
)

# The tornado is submit-then-poll (routes/sensitivity.py, services/tornado_runs.py):
# the submit admits the work and answers 202 with a run id, and the trial run is billed
# by the poll that hands the answer over. So this include carries the gate without its
# charge; a solve the proxy drops on the way back is never billed for an answer the
# client did not receive.
from suspensionlab.backend.api.routes.sensitivity import tornado_poll_router, tornado_router
from suspensionlab.backend.api.routes.solver_gate import solver_gate_admission_only
app.include_router(
    tornado_router,
    prefix="/api/v1",
    dependencies=[
        Depends(verify_api_key),
        Depends(solver_gate_admission_only),
        Depends(RateLimiter("rate_limit_simulate")),
    ],
)
app.include_router(
    tornado_poll_router,
    prefix="/api/v1",
    dependencies=[Depends(verify_api_key), Depends(RateLimiter("rate_limit_simulate"))],
)


# User settings route
app.include_router(users.router, prefix="/api/v1", dependencies=[Depends(RateLimiter("rate_limit_login"))])
app.include_router(users.router, dependencies=[Depends(RateLimiter("rate_limit_login"))])

# ── Revolutionary Features ────────────────────────────────────────────────────
from suspensionlab.backend.api.routes.share_routes import router as share_router
app.include_router(share_router, prefix="/api/v1")  # GET /reports/{token} is public; POST requires auth via frontend
app.include_router(share_router)

from suspensionlab.backend.api.routes.durability_routes import router as durability_router
app.include_router(durability_router, prefix="/api/v1", dependencies=[Depends(inline_compute_guard), Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(durability_router, dependencies=[Depends(inline_compute_guard), Depends(RateLimiter("rate_limit_simulate"))])

from suspensionlab.backend.api.routes.model_validity_routes import router as model_validity_router
app.include_router(model_validity_router, prefix="/api/v1", dependencies=[Depends(inline_compute_guard), Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(model_validity_router, dependencies=[Depends(inline_compute_guard), Depends(RateLimiter("rate_limit_simulate"))])

from suspensionlab.backend.api.routes.vnv_routes import router as vnv_router
app.include_router(vnv_router, prefix="/api/v1")
app.include_router(vnv_router)

# SL-20: solver labels come from the physics registry, not from UI strings.
from suspensionlab.backend.api.routes.solver_info_routes import router as solver_info_router
app.include_router(solver_info_router, prefix="/api/v1")
app.include_router(solver_info_router)

# ── Monetization Tier A ───────────────────────────────────────────────────────
from suspensionlab.backend.api.routes.usage_routes import router as usage_router
app.include_router(usage_router, prefix="/api/v1", dependencies=protected)
app.include_router(usage_router, dependencies=protected)

from suspensionlab.backend.api.routes.score_routes import router as score_router
app.include_router(score_router, prefix="/api/v1", dependencies=[Depends(RateLimiter("rate_limit_simulate"))])
app.include_router(score_router, dependencies=[Depends(RateLimiter("rate_limit_simulate"))])

# ── Trust & compliance (Tier C1) — public by design ──────────────────────────
from suspensionlab.backend.api.routes.trust_routes import router as trust_router
app.include_router(trust_router, prefix="/api/v1")

# ── Outbound webhooks (Tier C2) ───────────────────────────────────────────────
from suspensionlab.backend.api.routes.webhook_routes import router as webhook_router
app.include_router(webhook_router, prefix="/api/v1", dependencies=[Depends(RateLimiter("rate_limit_simulate"))])

# ── ApexSim 2.0 (v2): one mount, no v1 physics touched ───────────────────────
from suspensionlab.apexsim.router import router as apexsim_router
app.include_router(apexsim_router, prefix="/api/v2/apexsim")

from suspensionlab.backend.api.routes.run_routes import router as run_router
app.include_router(run_router, prefix="/api/v1", dependencies=protected)
app.include_router(run_router, dependencies=protected)

from suspensionlab.backend.api.routes.twin_routes import router as twin_router
app.include_router(twin_router, prefix="/api/v1/twins", dependencies=protected)
app.include_router(twin_router, prefix="/twins", dependencies=protected)
app.include_router(twin_router, prefix="/api/v1/twin", dependencies=protected)
app.include_router(twin_router, prefix="/twin", dependencies=protected)

from suspensionlab.backend.api.routes.experiment_routes import router as experiment_router
app.include_router(experiment_router, prefix="/api/v1", dependencies=protected)
app.include_router(experiment_router, dependencies=protected)

from suspensionlab.backend.api.routes.correlation_routes import router as correlation_router
app.include_router(correlation_router, prefix="/api/v1", dependencies=protected)
app.include_router(correlation_router, dependencies=protected)

from suspensionlab.backend.api.routes.decision_routes import router as decision_router
app.include_router(decision_router, prefix="/api/v1", dependencies=protected)
app.include_router(decision_router, dependencies=protected)

from suspensionlab.backend.api.routes.scim_routes import router as scim_router
app.include_router(scim_router, prefix="/api/v1")

from suspensionlab.backend.api.routes.sso_routes import router as sso_router
app.include_router(sso_router, prefix="/api/v1")

from suspensionlab.backend.api.routes.saml_routes import router as saml_router
app.include_router(saml_router, prefix="/api/v1")

from suspensionlab.backend.api.routes.organization_routes import router as org_router
app.include_router(org_router, prefix="/api/v1", dependencies=protected)

from suspensionlab.backend.api.routes.retention_routes import router as retention_router
app.include_router(retention_router, prefix="/api/v1", dependencies=protected)

from suspensionlab.backend.api.routes.search_routes import router as search_router
app.include_router(search_router, prefix="/api/v1", dependencies=protected)

from suspensionlab.backend.api.routes.cae_routes import router as cae_router
app.include_router(cae_router, prefix="/api/v1", dependencies=protected)

from suspensionlab.backend.api.routes.question_routes import router as question_router
app.include_router(question_router, prefix="/api/v1", dependencies=protected)
app.include_router(question_router, dependencies=protected)

from suspensionlab.backend.api.routes.trial_routes import router as trial_router
app.include_router(trial_router, prefix="/api/v1")
app.include_router(trial_router)

from suspensionlab.backend.api.routes.decision_loop_routes import router as decision_loop_router
app.include_router(decision_loop_router, prefix="/api/v1", dependencies=protected)
app.include_router(decision_loop_router, dependencies=protected)

from suspensionlab.backend.api.routes.setup_engineering_routes import router as setup_engineering_router
app.include_router(setup_engineering_router, prefix="/api/v1", dependencies=protected)
app.include_router(setup_engineering_router, dependencies=protected)
from suspensionlab.backend.api.routes.prerace_routes import router as prerace_router
app.include_router(prerace_router, prefix="/api/v1", dependencies=[*protected, Depends(solver_gate)])
app.include_router(prerace_router, dependencies=[*protected, Depends(solver_gate)])
from suspensionlab.backend.api.routes.engineering_maps_routes import router as maps_router
app.include_router(maps_router, prefix="/api/v1", dependencies=[*protected, Depends(solver_gate)])
app.include_router(maps_router, dependencies=[*protected, Depends(solver_gate)])
from suspensionlab.backend.api.routes.stint_routes import router as stint_router
app.include_router(stint_router, prefix="/api/v1", dependencies=[*protected, Depends(solver_gate)])
app.include_router(stint_router, dependencies=[*protected, Depends(solver_gate)])
from suspensionlab.backend.api.routes.run_registry_routes import router as run_registry_router
app.include_router(run_registry_router, prefix="/api/v1", dependencies=protected)
app.include_router(run_registry_router, dependencies=protected)

from suspensionlab.backend.api.routes.evidence_graph_routes import router as evidence_graph_router
app.include_router(evidence_graph_router, prefix="/api/v1", dependencies=protected)
app.include_router(evidence_graph_router, dependencies=protected)

from suspensionlab.backend.api.routes.blind_session_routes import router as blind_session_router
app.include_router(blind_session_router, prefix="/api/v1", dependencies=protected)
app.include_router(blind_session_router, dependencies=protected)

from suspensionlab.backend.api.routes.blind_calibration_routes import router as blind_calibration_router
app.include_router(blind_calibration_router, prefix="/api/v1", dependencies=protected)
app.include_router(blind_calibration_router, dependencies=protected)

from suspensionlab.backend.api.routes.parameter_trust_routes import router as parameter_trust_router
app.include_router(parameter_trust_router, prefix="/api/v1", dependencies=protected)
app.include_router(parameter_trust_router, dependencies=protected)

from suspensionlab.backend.api.routes.solver_interop_routes import router as solver_interop_router
app.include_router(solver_interop_router, prefix="/api/v1", dependencies=protected)
app.include_router(solver_interop_router, dependencies=protected)





@app.get("/")
async def root():
    return {"message": "SuspensionLab backend running"}

@app.get("/health")
async def health_check():
    """Liveness probe: confirms the process is alive and accepting connections.

    Also publishes the compute budget the guard is working from, so whether this
    instance can hold a given request is answerable from outside instead of from a
    refusal. Ceiling, its source, resident, free and the reserve, and nothing else.
    """
    from suspensionlab.backend.core.memory_budget import memory_snapshot
    from suspensionlab.backend.services.build_identity import build_identity
    return {
        "status": "alive",
        "timestamp": time.time(),
        "build": build_identity(),
        "memory": memory_snapshot(),
    }

@app.get("/health/physics")
async def physics_health_check():
    """Cached deploy-time proof. No auth, database access or caller-supplied solve."""
    report = getattr(app.state, "physics_deploy_report", {"status": "fail", "checks": [], "error": "not_checked"})
    return JSONResponse(report, status_code=200 if report.get("status") == "pass" else 503)


@app.get("/api/v1/me")
async def get_current_user(user: dict = Depends(verify_api_key)):
    # Legacy fallback, most places should use UserContext directly via /auth/me
    return {"user_id": user.user_id if hasattr(user, "user_id") else user.get("user_id"), 
            "plan": user.plan if hasattr(user, "plan") else user.get("plan", PlanTier.FREE)}

@app.get("/ready")
async def readiness():
    """
    Readiness probe (Step 5): verifies all critical runtime dependencies are usable:
    - PostgreSQL Database (SELECT 1)
    - Redis Task Queue / Cache (PING)
    Returns HTTP 200 when ready, HTTP 503 if any dependency is impaired.
    """
    from suspensionlab.backend.observability import record_dependency_health
    from suspensionlab.backend.services.build_identity import build_identity as build_identity_for_error
    from suspensionlab.backend.database.core import sync_db_pool_metrics
    from suspensionlab.backend.core.redis_client import get_async_redis

    db_ok = False
    redis_ok = False
    errors = {}

    # Check Database
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        errors["database"] = str(exc)

    # Check Redis
    try:
        r = get_async_redis()
        if r is not None:
            pong = await r.ping()
            if pong:
                redis_ok = True
            else:
                errors["redis"] = "ping returned falsy"
        else:
            # Fallback to checking sync redis connection from RQ
            try:
                from suspensionlab.backend.workers.task_queue import job_queue
                pong = job_queue.connection.ping()
                if pong:
                    redis_ok = True
                else:
                    errors["redis"] = "redis ping returned falsy"
            except Exception as rq_exc:
                errors["redis"] = f"redis client unavailable: {rq_exc}"
    except Exception as exc:
        errors["redis"] = str(exc)

    # Record real dependency health gauges and sync DB pool
    record_dependency_health(db_ok=db_ok, redis_ok=redis_ok)
    sync_db_pool_metrics()

    redis_required = bool((os.getenv("REDIS_URL") or "").strip())
    is_ready = db_ok and (redis_ok or not redis_required)

    if not is_ready:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unready",
                "database": "healthy" if db_ok else "unreachable",
                "redis": "healthy" if redis_ok else ("unreachable" if redis_required else "disabled_in_process"),
                "errors": errors,
                "build": build_identity_for_error(),
            }
        )

    from suspensionlab.backend.services.build_identity import build_identity
    return {
        "status": "ready",
        "database": "healthy",
        "redis": "healthy" if redis_ok else "disabled_in_process",
        "build": build_identity(),
    }

from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi import status
import secrets

metrics_security = HTTPBasic()

def verify_metrics_auth(credentials: HTTPBasicCredentials = Depends(metrics_security)):
    target_user = os.environ.get("METRICS_USERNAME")
    target_pass = os.environ.get("METRICS_PASSWORD")
    if not target_user or not target_pass:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Metrics auth not configured")
    correct_username = secrets.compare_digest(credentials.username, target_user)
    correct_password = secrets.compare_digest(credentials.password, target_pass)
    if not (correct_username and correct_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username

@app.get("/metrics", dependencies=[Depends(verify_metrics_auth)])
async def metrics():
    """Exposes Prometheus metrics for scraping with fresh pool and queue gauges."""
    from suspensionlab.backend.database.core import sync_db_pool_metrics
    from suspensionlab.backend.workers.orchestrator import refresh_queue_depth
    sync_db_pool_metrics()
    refresh_queue_depth()
    return Response(generate_latest(), media_type="text/plain")


if not is_prod_or_trial:
    from suspensionlab.backend.api.docs import router as docs_router
    app.include_router(docs_router)

