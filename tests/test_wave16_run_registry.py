"""Wave 16: conservation budget and run sealing."""
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from suspensionlab.backend.api.main import app
from suspensionlab.backend.services.run_registry import (
    BudgetRequest, RunRecordRequest, build_budget, seal_run, verify_sealed)


def _b(delta, terms):
    return BudgetRequest(run_id="R-2", reference_run_id="R-1", delta_s=delta, terms=terms)


def test_budget_sums_and_ranks():
    out = build_budget(_b(-0.42, [
        {"subsystem": "tire", "delta_s": -0.11, "sensitivity_id": "S-2"},
        {"subsystem": "aero", "delta_s": -0.31, "sensitivity_id": "S-1"}]))
    assert out["ok"] and [t["subsystem"] for t in out["terms"]] == ["aero", "tire"]
    assert out["conservation_check_s"] <= 0.001


def test_budget_that_does_not_sum_is_an_error_not_a_budget():
    out = build_budget(_b(-0.42, [{"subsystem": "aero", "delta_s": -0.19, "sensitivity_id": "S-1"}]))
    assert not out["ok"] and out["error"] == "CONSERVATION_FAILED"


def test_orphan_term_rejected():
    out = build_budget(_b(-0.1, [{"subsystem": "aero", "delta_s": -0.1}]))
    assert out["error"] == "ORPHAN_TERMS"


def _run(**kw):
    d = dict(run_id="R-1", created_at="2026-11-29T00:00:00Z", track={"id": "spa"}, car={"id": "gt3"},
             setup={"k": 1}, models={"solver": "x"}, result={"lap_time_s": 130.6},
             tire_data_source="PUBLISHED_REFERENCE", provenance=["S-1"])
    d.update(kw)
    return RunRecordRequest(**d)


def test_run_without_tire_source_is_refused():
    assert seal_run(_run(tire_data_source=None))["error"] == "NO_TIRE_DATA_SOURCE"


def test_prediction_vs_correlated_and_export_gate():
    p = seal_run(_run())
    assert p["record"]["label"] == "PREDICTION" and not p["export_allowed_as_result"]
    ok = seal_run(_run(correlation={"logged_lap_id": "L-1", "tolerance_s": 0.5, "achieved_s": 0.31}))
    assert ok["record"]["label"] == "CORRELATED" and ok["export_allowed_as_result"]
    bad = seal_run(_run(correlation={"logged_lap_id": "L-1", "tolerance_s": 0.5, "achieved_s": 0.9}))
    assert bad["record"]["label"] == "PREDICTION"


def test_seal_detects_tampering():
    s = seal_run(_run())
    assert verify_sealed(s["record"], s["sha256"])
    s["record"]["result"]["lap_time_s"] = 129.0
    assert not verify_sealed(s["record"], s["sha256"])


def test_nan_rejected():
    with pytest.raises(ValidationError):
        _b(float("nan"), [{"subsystem": "a", "delta_s": 0.0, "sensitivity_id": "S"}])


@pytest.mark.asyncio
async def test_routes_require_auth():
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        for p in ("budget", "seal", "verify"):
            assert (await c.post(f"/api/v1/runs/{p}", json={})).status_code in (401, 403)
