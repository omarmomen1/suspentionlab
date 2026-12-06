"""
tests/test_iso8608_heatmap_route.py
===================================
POST /api/v1/iso8608-heatmap returned no usable grid.

Three defects stacked on top of each other, in this order:

1. `payload.params.model_dump()` — QuarterCarParams is a dataclass, not a pydantic
   model, so the route raised AttributeError before a single simulation ran. The
   endpoint answered 500 for every Enterprise caller.
2. `"velocity": v / 3.6` — RoadProfile has no `velocity` field (it is `speed_mps`),
   so once (1) was fixed every one of the 64 cells raised TypeError.
3. `"profile_type": "random"` — the `random` road ignores `iso_class` and `speed_mps`
   entirely, so once (2) was fixed all 64 cells would come back with the same number:
   a heatmap with no gradient on either axis.

And the shape of the failure mattered: each failed cell was swallowed and filled with
0.0, so a broken grid read as a real result instead of an error.

These tests fail on master and pass on the fix.
"""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import sensitivity as heatmap_route
from suspensionlab.backend.api.routes.sensitivity import IsoHeatmapRequest, iso8608_heatmap
from suspensionlab.physics.quarter_car import QuarterCarParams
from suspensionlab.shared.models import PlanTier

ENTERPRISE = SimpleNamespace(plan=PlanTier.ENTERPRISE, user_id="admin-001")


def _request() -> IsoHeatmapRequest:
    return IsoHeatmapRequest(params=QuarterCarParams())


# ── 1. The payload the route is declared to accept actually works ─────────────


def test_params_dataclass_converts_to_kwargs():
    """No model_dump() on a dataclass: the dict it produces must build a QuarterCarParams."""
    kwargs = heatmap_route._quarter_car_params_dict(QuarterCarParams())
    assert isinstance(kwargs, dict)
    assert "m_s" in kwargs and "k_s" in kwargs
    # Round-trips into the model the solver takes.
    rebuilt = QuarterCarParams(**kwargs)
    assert rebuilt.m_s == QuarterCarParams().m_s


# ── 2. Every cell is a real ISO 8608 road at the requested speed ─────────────


@pytest.mark.asyncio
async def test_heatmap_builds_iso8608_profiles_at_the_requested_speed(monkeypatch):
    """The profile handed to each cell must be an ISO 8608 road at v/3.6 m/s."""
    seen = []

    async def spy(params_dict, profile_dict):
        seen.append((dict(params_dict), dict(profile_dict)))
        return {"rms_body_accel_wk": 1.0}

    monkeypatch.setattr(heatmap_route, "_run_one", spy)
    await iso8608_heatmap(_request(), user=ENTERPRISE)

    assert len(seen) == 64
    speeds = sorted({round(p["speed_mps"], 6) for _, p in seen})
    assert len(speeds) == 8, speeds  # one speed per velocity column
    assert speeds[0] == pytest.approx(10 / 3.6, rel=1e-9)
    assert speeds[-1] == pytest.approx(130 / 3.6, rel=1e-9)

    for params_dict, profile in seen:
        assert profile["profile_type"] == "iso8608"
        assert "velocity" not in profile
        assert "speed_mps" in profile
        assert profile["iso_class"] in list("ABCDEFGH")
        assert isinstance(params_dict, dict) and "m_s" in params_dict

    classes = [p["iso_class"] for _, p in seen]
    assert classes[:8] == list("ABCDEFGH")
    assert set(classes) == set("ABCDEFGH")


# ── 3. The grid is real: positive, and it varies on both axes ────────────────


@pytest.mark.asyncio
async def test_heatmap_returns_a_real_grid():
    """One real run: 64 cells, none of them a fabricated zero, gradient on both axes."""
    out = await iso8608_heatmap(_request(), user=ENTERPRISE)

    grid = out["grid_rms_accel"]
    assert len(grid) == 8 and all(len(row) == 8 for row in grid)
    assert out["iso_classes"] == list("ABCDEFGH")
    assert len(out["velocities_kmh"]) == 8

    flat = [v for row in grid for v in row]
    assert all(v > 0.0 for v in flat), f"zero cell in the grid: {flat}"

    # A road class is 4x rougher than the one above it (G_d(n0): A 16e-6 ... H 262144e-6),
    # so RMS body acceleration must rise with class at a fixed speed.
    for row in grid:
        assert row[0] < row[3] < row[7], row

    # Speed scales the temporal PSD, so the same class at 130 km/h must not equal 10 km/h.
    for col in range(8):
        column = [grid[row_idx][col] for row_idx in range(8)]
        assert max(column) > min(column), column


# ── 4. A failed cell is an error, not a zero ─────────────────────────────────


@pytest.mark.asyncio
async def test_heatmap_reports_a_failed_cell_instead_of_filling_zero(monkeypatch):
    """A cell that does not converge must not be reported as 0.0 m/s²."""

    async def failing(params_dict, profile_dict):
        if profile_dict["iso_class"] == "H":
            raise ValueError("solver diverged")
        return {"rms_body_accel_wk": 1.0}

    monkeypatch.setattr(heatmap_route, "_run_one", failing)

    with pytest.raises(HTTPException) as exc:
        await iso8608_heatmap(_request(), user=ENTERPRISE)

    assert exc.value.status_code == 500
    detail = exc.value.detail
    assert "8 of 64 cells" in detail
    assert "class H" in detail
    assert "solver diverged" in detail


# ── 5. The plan gate is unchanged ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_heatmap_still_requires_enterprise(monkeypatch):
    called = []

    async def spy(params_dict, profile_dict):  # pragma: no cover - must not run
        called.append(profile_dict)
        return {"rms_body_accel_wk": 1.0}

    monkeypatch.setattr(heatmap_route, "_run_one", spy)

    with pytest.raises(HTTPException) as exc:
        await iso8608_heatmap(_request(), user=SimpleNamespace(plan=PlanTier.PRO, user_id="u-1"))

    assert exc.value.status_code == 403
    assert called == []
