"""Single-service hosting: serve the studio's static export from the API's origin.

See docs/hosting-single-service.md. Everything here is inert unless
SERVE_STATIC_SITE=1, so the current two-service deployment (Next studio + API) is
unchanged: with the flag off, install() is never called and no route changes.

In the single-service deployment the Next server is gone, so three things it did
move here, and nothing else does:

* frontend/middleware.ts - the route guard. Same PUBLIC_ROUTES, same fail-safe
  (active only when JWT_SECRET is set), same rule that only a request with no
  session cookie at all is sent to the login page.
* frontend/next.config.mjs - the four redirects, and StaticFiles in place of the
  Next file server for the exported pages.
* the response headers next.config.mjs set on every path.

/api is never touched: it passes straight through to the API routes, which keeps
the guard off API paths exactly as the Next middleware did.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final
from urllib.parse import quote

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Copied from frontend/middleware.ts. tests/test_single_service_hosting.py asserts
# the two lists are identical, so they cannot drift apart.
PUBLIC_ROUTES: Final[tuple[str, ...]] = (
    "/",
    "/pricing",
    "/docs",
    "/auth/login",
    "/auth/register",
    "/auth/forgot",
    "/legal",
    "/health",
    "/ready",
)

# Copied from frontend/next.config.mjs redirects(). Same status (307, permanent: false).
REDIRECTS: Final[dict[str, str]] = {
    "/lapsim": "/lap-sim",
    "/login": "/auth/login",
    "/alternative-to-msc-adams": "/",
    "/7dof": "/full-car",
}

# Cookies the studio sets (frontend/lib/auth). Only their presence is checked.
SESSION_COOKIES: Final[tuple[str, ...]] = ("sl_token", "sl_refresh_token")

# The Next middleware treated these as static and never guarded them.
UNGUARDED_PREFIXES: Final[tuple[str, ...]] = ("/_next", "/api", "/onboarding")

# Same four headers next.config.mjs set on /:path*.
SECURITY_HEADERS: Final[tuple[tuple[str, str], ...]] = (
    ("x-content-type-options", "nosniff"),
    ("x-frame-options", "DENY"),
    ("referrer-policy", "strict-origin-when-cross-origin"),
    ("permissions-policy", "camera=(), microphone=(), geolocation=()"),
)

STATIC_DIR_ENV = "STATIC_SITE_DIR"
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[4] / "static"
REPORT_SHELL = Path("report") / "_" / "index.html"


def enabled() -> bool:
    return os.environ.get("SERVE_STATIC_SITE", "").strip() == "1"


def static_root() -> Path | None:
    """The exported site, or None when this deployment has no export to serve."""
    raw = os.environ.get(STATIC_DIR_ENV) or str(DEFAULT_STATIC_DIR)
    root = Path(raw)
    return root if (root / "index.html").is_file() else None


def guard_enabled() -> bool:
    """Mirror middleware.ts: the guard runs only when JWT_SECRET is set.

    STATIC_GUARD=0 or 1 overrides it, for the switch day, if the two hosts are
    found to disagree about JWT_SECRET (docs/hosting-single-service.md, step 4).
    A guard that turns on where it was off would start bouncing logged-out
    visitors off pages they can see today.
    """
    override = os.environ.get("STATIC_GUARD", "").strip()
    if override in ("0", "1"):
        return override == "1"
    return bool(os.environ.get("JWT_SECRET", "").strip())


def _is_public(path: str) -> bool:
    return any(path == route or path.startswith(route + "/") for route in PUBLIC_ROUTES)


def _is_unguarded(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in UNGUARDED_PREFIXES) or "." in path


def _has_session(scope: Scope) -> bool:
    raw = Headers(scope=scope).get("cookie") or ""
    names = {part.split("=", 1)[0].strip() for part in raw.split(";") if "=" in part}
    return any(name in names for name in SESSION_COOKIES)


def _cache_control(path: str) -> str:
    # Hashed build assets never change under their name; pages must not be cached
    # hard, because a deploy replaces them.
    if path.startswith("/_next/static/"):
        return "public, max-age=31536000, immutable"
    return "no-cache"


class StaticStudio:
    """ASGI middleware: redirects, the route guard, then static files.

    Anything it does not recognise falls through to the API, so a path this file
    does not know about answers exactly as it does today (a JSON 404 for a route
    that does not exist, a real API response for /api/...).
    """

    def __init__(self, app: ASGIApp, root: Path, guard: bool) -> None:
        self.app = app
        self.root = Path(root).resolve()
        self.guard = guard
        self.report_shell = self.root / REPORT_SHELL

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path") or "/"

        if path.startswith("/api"):
            await self.app(scope, receive, send)
            return

        target = REDIRECTS.get(path)
        if target is not None:
            await self._respond(RedirectResponse(target, status_code=307), scope, receive, send)
            return

        if (
            self.guard
            and not _is_unguarded(path)
            and not _is_public(path)
            and not _has_session(scope)
        ):
            # safe="" so the path is escaped the way the Next middleware escaped it.
            login = f"/auth/login?redirect={quote(path, safe='')}"
            await self._respond(RedirectResponse(login, status_code=307), scope, receive, send)
            return

        resolved = self._resolve(path)
        if resolved is not None:
            response = FileResponse(resolved)
            response.headers["cache-control"] = _cache_control(path)
            await self._respond(response, scope, receive, send)
            return

        await self.app(scope, receive, send)

    def _resolve(self, path: str) -> Path | None:
        rel = path.lstrip("/")
        candidate = (self.root / rel).resolve() if rel else self.root
        try:
            candidate.relative_to(self.root)
        except ValueError:
            return None  # ../ escape attempt
        if candidate.is_dir():
            index = candidate / "index.html"
            return index if index.is_file() else None
        if candidate.is_file():
            return candidate
        if path.startswith("/report/") and self.report_shell.is_file():
            # One exported shell stands in for every share link.
            return self.report_shell
        return None

    async def _respond(self, response: Response, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for key, value in SECURITY_HEADERS:
                    headers.setdefault(key, value)
            await send(message)

        await response(scope, receive, send_with_headers)


def install(app) -> None:
    """Add the static site to a FastAPI app. No-op when the flag is off."""
    if not enabled():
        return
    root = static_root()
    if root is None:
        raise RuntimeError(
            f"SERVE_STATIC_SITE=1 but no exported site found at "
            f"{os.environ.get(STATIC_DIR_ENV) or DEFAULT_STATIC_DIR} (no index.html). "
            "Build the frontend with NEXT_OUTPUT=export and copy out/ there."
        )
    app.add_middleware(StaticStudio, root=root, guard=guard_enabled())


def register_healthz(app) -> None:
    """GET /healthz - the probe Render points at in the single-service deployment.

    It answers 200 only when the process is up AND the solver package imports. It
    cannot answer 200 for a missing or broken solver image, which is the failure a
    plain liveness ping hides. What it does not do: run a solve, so a solver that
    dies inside a live process after import is not caught here (a request that
    needs it fails, and the runbook says so).
    """

    async def healthz() -> JSONResponse:
        problems: list[str] = []
        try:
            import suspensionlab.physics.quarter_car as quarter_car
            import suspensionlab.physics.full_car  # noqa: F401  (numba kernels load here)

            if not hasattr(quarter_car, "run_quarter_car_analysis"):
                problems.append("solver: quarter_car has no run_quarter_car_analysis")
        except Exception as exc:  # pragma: no cover - only on a broken image
            problems.append(f"solver: {type(exc).__name__}: {exc}")

        try:
            from suspensionlab.backend.services.build_identity import build_identity

            build = build_identity()
        except Exception:  # pragma: no cover - build identity is decoration here
            build = None

        body = {"status": "ok" if not problems else "fail", "checks": {"solver": problems or "ok"}, "build": build}
        return JSONResponse(body, status_code=200 if not problems else 503, headers={"cache-control": "no-store"})

    app.add_api_route("/healthz", healthz, methods=["GET"], include_in_schema=False)
