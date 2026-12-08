"""Auto-Tune must not treat a model failure as an expensive candidate."""
from types import SimpleNamespace

import pytest

from suspensionlab.backend.api.routes import optimize as optimize_route
from suspensionlab.shared.models import OptimizeRequest, QuarterCarParamsSchema, RoadProfileSchema


@pytest.mark.asyncio
async def test_auto_tune_reports_model_evaluation_failure(monkeypatch):
    def fail_evaluation(*args, **kwargs):
        raise RuntimeError("forced solver evaluation failure")

    def evaluate_once(objective, x0, **kwargs):
        cost = objective(x0)
        return SimpleNamespace(success=True, fun=cost, x=x0, nit=1, message="converged")

    monkeypatch.setattr(
        "suspensionlab.physics.quarter_car.run_quarter_car_analysis", fail_evaluation
    )
    monkeypatch.setattr("scipy.optimize.minimize", evaluate_once)

    request = OptimizeRequest(
        params=QuarterCarParamsSchema(),
        profile=RoadProfileSchema(),
    )
    response = await optimize_route.auto_tune_suspension(request, user=None, gate=None)

    assert response["status"] == "failed"
    assert response["failure_type"] == "evaluation_failed"
    assert "model could not evaluate" in response["message"].lower()
    assert "forced solver evaluation failure" in response["message"]
