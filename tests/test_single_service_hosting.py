"""Single-service hosting (docs/hosting-single-service.md).

Two things are worth a test, because both fail silently:

* the route guard and the redirects were copied out of the Next app into Python,
  and a copy that drifts either guards too much (visitors bounced off pages they
  can see today) or too little (pages served where the app used to redirect);
* the static site must stay completely inert until SERVE_STATIC_SITE=1, because
  the two-service deployment is what is live right now.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from suspensionlab.backend.api import static_site

REPO = Path(__file__).resolve().parents[1]
MIDDLEWARE = REPO / "frontend" / "middleware.ts"
NEXT_CONFIG = REPO / "frontend" / "next.config.mjs"


def _site(tmp_path: Path, guard: bool = False) -> TestClient:
    (tmp_path / "index.html").write_text("<html>home</html>")
    (tmp_path / "pricing").mkdir()
    (tmp_path / "pricing" / "index.html").write_text("<html>pricing</html>")
    (tmp_path / "_next" / "static" / "chunks").mkdir(parents=True)
    (tmp_path / "_next" / "static" / "chunks" / "app.js").write_text("console.log(1)")
    (tmp_path / "report" / "_").mkdir(parents=True)
    (tmp_path / "report" / "_" / "index.html").write_text("<html>report shell</html>")

    app = FastAPI()

    @app.get("/api/v1/ping")
    def ping() -> dict:
        return {"ok": True}

    app.add_middleware(static_site.StaticStudio, root=tmp_path, guard=guard)
    return TestClient(app, follow_redirects=False)


# ── parity with the Next app ────────────────────────────────────────────────


def test_public_routes_match_middleware() -> None:
    source = MIDDLEWARE.read_text()
    block = source.split("const PUBLIC_ROUTES = [", 1)[1].split("];", 1)[0]
    listed = tuple(re.findall(r'"([^"]+)"', block))
    assert listed == static_site.PUBLIC_ROUTES, (
        "PUBLIC_ROUTES in middleware.ts and static_site.py disagree; one of them now "
        "guards a different set of pages than the other"
    )


def test_redirects_match_next_config() -> None:
    source = NEXT_CONFIG.read_text()
    pairs = re.findall(r'source:\s*"([^"]+)",\s*destination:\s*"([^"]+)"', source)
    assert dict(pairs) == static_site.REDIRECTS, "redirects drifted from next.config.mjs"


def test_export_mode_is_opt_in_in_next_config() -> None:
    source = NEXT_CONFIG.read_text()
    assert 'output: EXPORT ? "export" : "standalone"' in source
    assert 'process.env.NEXT_OUTPUT === "export"' in source


# ── inert by default ────────────────────────────────────────────────────────


def test_install_is_a_no_op_without_the_flag(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("SERVE_STATIC_SITE", raising=False)
    app = FastAPI()
    before = len(app.user_middleware)
    static_site.install(app)
    assert len(app.user_middleware) == before
    assert static_site.enabled() is False


def test_install_refuses_to_start_with_no_site(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("SERVE_STATIC_SITE", "1")
    monkeypatch.setenv("STATIC_SITE_DIR", str(tmp_path / "missing"))
    with pytest.raises(RuntimeError, match="no exported site"):
        static_site.install(FastAPI())


# ── serving ─────────────────────────────────────────────────────────────────


def test_serves_pages_and_hashed_assets(tmp_path) -> None:
    client = _site(tmp_path)
    home = client.get("/")
    assert home.status_code == 200 and "home" in home.text
    assert home.headers["x-frame-options"] == "DENY"
    assert home.headers["cache-control"] == "no-cache"

    pricing = client.get("/pricing")
    assert pricing.status_code == 200 and "pricing" in pricing.text

    asset = client.get("/_next/static/chunks/app.js")
    assert asset.status_code == 200
    assert "immutable" in asset.headers["cache-control"]


def test_every_share_link_gets_the_one_report_shell(tmp_path) -> None:
    client = _site(tmp_path)
    for token in ("abc123", "d41d8cd98f00b204e9800998ecf8427e", "not-a-token"):
        resp = client.get(f"/report/{token}")
        assert resp.status_code == 200
        assert "report shell" in resp.text


def test_api_passes_through_untouched(tmp_path) -> None:
    client = _site(tmp_path, guard=True)  # guarded, but /api must not be
    assert client.get("/api/v1/ping").json() == {"ok": True}


def test_redirects(tmp_path) -> None:
    client = _site(tmp_path)
    for source, target in static_site.REDIRECTS.items():
        resp = client.get(source)
        assert resp.status_code == 307, source
        assert resp.headers["location"] == target


def test_guard_matches_the_next_middleware(tmp_path) -> None:
    client = _site(tmp_path, guard=True)

    # No cookie at all -> login, with the path kept for the way back.
    bounced = client.get("/full-car")
    assert bounced.status_code == 307
    assert bounced.headers["location"] == "/auth/login?redirect=%2Ffull-car"

    # Public pages are never bounced.
    assert client.get("/pricing").status_code == 200

    # A session cookie, even one the backend may reject, is left to the client.
    seen = client.get("/full-car", cookies={"sl_token": "stale"})
    assert seen.status_code in (200, 404)  # 404: no such page in this fixture


def test_guard_off_serves_pages_to_everyone(tmp_path) -> None:
    client = _site(tmp_path, guard=False)
    assert client.get("/full-car").status_code == 404  # served, not bounced


def test_path_traversal_is_not_served(tmp_path) -> None:
    client = _site(tmp_path)
    resp = client.get("/../../etc/passwd")
    assert resp.status_code == 404
    assert "root:" not in resp.text


def test_unknown_static_path_falls_through_to_the_api(tmp_path) -> None:
    client = _site(tmp_path)
    assert client.get("/no-such-page").status_code == 404


# ── the probe ───────────────────────────────────────────────────────────────


def test_healthz_reports_a_broken_solver(monkeypatch) -> None:
    app = FastAPI()
    static_site.register_healthz(app)
    client = TestClient(app)

    ok = client.get("/healthz")
    assert ok.status_code == 200, ok.text
    assert ok.json()["checks"]["solver"] == "ok"

    import suspensionlab.physics.quarter_car as quarter_car

    monkeypatch.delattr(quarter_car, "run_quarter_car_analysis", raising=False)
    broken = client.get("/healthz")
    assert broken.status_code == 503
    assert broken.json()["status"] == "fail"
