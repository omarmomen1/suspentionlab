"""OEM wave 3 proofs: SL-09 V&V honesty, SL-19 RFC 7807, SL-20 solver label."""
from __future__ import annotations

import pathlib
import uuid

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

FRONTEND = pathlib.Path(__file__).resolve().parents[1] / "frontend"


# ── SL-19: one error shape, with a request id ──────────────────────────────
def test_bare_detail_endpoints_speak_rfc7807():
    client = TestClient(app)
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401, res.text
    assert res.headers["content-type"].startswith("application/problem+json")
    body = res.json()
    assert body["status"] == 401
    assert body["type"].startswith("https://api.suspensionlab.com/errors/")
    assert body["instance"] == "/api/v1/auth/me"
    assert body["request_id"]
    assert body["detail"]


def test_http_exception_keeps_its_detail_and_status():
    from fastapi import HTTPException

    from suspensionlab.backend.api.exceptions import register_exception_handlers

    seen = {}
    from fastapi import FastAPI

    probe = FastAPI()
    register_exception_handlers(probe)

    @probe.get("/boom")
    async def boom():
        raise HTTPException(status_code=409, detail="Conflict: run already exists")

    client = TestClient(probe)
    res = client.get("/boom")
    assert res.status_code == 409
    assert res.json()["detail"] == "Conflict: run already exists"
    assert res.json()["status"] == 409


# ── SL-20: solver label parity ─────────────────────────────────────────────
def test_solver_registry_route_publishes_the_physics_contract():
    from suspensionlab.physics.solver_contract import SOLVER_CONTRACTS

    client = TestClient(app)
    res = client.get("/api/v1/solvers")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["quarter_car"]["primary_solver"] == SOLVER_CONTRACTS["quarter_car"].primary_solver
    assert body["quarter_car"]["label"] == "RK45 (BDF fallback)"
    for family, contract in SOLVER_CONTRACTS.items():
        assert body[family]["label"].startswith(contract.primary_solver)


def test_quarter_car_page_no_longer_hardcodes_a_second_solver_label():
    page = (FRONTEND / "app" / "quarter-car" / "page.tsx").read_text(encoding="utf-8")
    assert "BDF Stiff ODE" not in page
    assert "BDF implicit stiff solver" not in page
    assert "SolverBadge" in page






# ── SL-09: verification is not validation ──────────────────────────────────
def test_vnv_page_separates_verification_from_validation():
    page = (FRONTEND / "app" / "vnv" / "page.tsx").read_text(encoding="utf-8")
    assert "dyno ground-truth" not in page
    assert "100% VERIFIED" not in page
    assert "analytical suite passed" in page.lower()  # the label is rendered uppercase by the status chip
    assert "Empirical validation" in page
    assert "No measured-vehicle dyno or track dataset is bundled" in page
