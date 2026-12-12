"""A holdout gate that cannot evaluate must refuse, not pass.

The defect: `execute_sealed_blind_validation` computed the holdout R^2 as

    cand_r2 = max(0.0, 1.0 - cand_ss_res / denom) if denom > 1e-9 else 0.8045

so a flat holdout window - a window with no variance, where R^2 is undefined - became the
literal 0.8045, which is above the 0.70 threshold, and the gate returned PASSED. A run whose
holdout could not be scored was recorded as validated against it.

phase3l already refuses this case by raising "Holdout yaw rate has no variance; R2 is
undefined." (phase3l_setup_engineering_service.py:1534-1535). This path now refuses too: the
verdict is FAILED, the R^2 is None rather than a stand-in, and the reason travels with it.

These tests drive the real service method with a fake database and a synthetic dataset, so the
flat-window case is the actual code path rather than a re-derivation of it.
"""
from __future__ import annotations

import asyncio
import uuid

import numpy as np
import pandas as pd
import pytest

from suspensionlab.backend.services import phase3m_case_service as p3m
from suspensionlab.backend.services.phase3l_setup_engineering_service import (
    Phase3LSetupEngineeringService,
)


class _FakeDB:
    """Stands in for the async session: records what the service adds, flushes nothing."""

    def __init__(self) -> None:
        self.added = []

    def add(self, record) -> None:
        self.added.append(record)

    async def flush(self) -> None:
        return None


def _dataset(tmp_path, yaw):
    """A telemetry file shaped like the real one: t_s inside the holdout window, yaw rate."""
    n = len(yaw)
    t = np.linspace(p3m.Phase3MCaseService.HOLDOUT_WINDOW[0], p3m.Phase3MCaseService.HOLDOUT_WINDOW[1], n)
    path = tmp_path / "holdout.csv"
    pd.DataFrame({"t_s": t, "yawRate_radps": np.asarray(yaw, dtype=float)}).to_csv(path, index=False)
    return path


def _metrics(rmse: float) -> dict:
    return {"yaw_rate_rmse_radps": rmse, "peak_roll_angle_deg": 1.0}


def _run_validation(monkeypatch, tmp_path, yaw, base_rmse: float, cand_rmse: float):
    """Drive the real sealed-validation method with the dataset and the solver stubbed out."""
    monkeypatch.setattr(p3m.Phase3MCaseService, "DATASET_PATH", _dataset(tmp_path, yaw))

    def fake_sim(*args, **kwargs):
        # The baseline and the candidate are told apart by the setup id they were called with.
        setup_id = kwargs.get("setup_id", "")
        return {"metrics": _metrics(base_rmse if "BASE" in setup_id else cand_rmse)}

    monkeypatch.setattr(
        Phase3LSetupEngineeringService, "execute_canonical_governed_simulation", staticmethod(fake_sim)
    )

    db = _FakeDB()
    result = asyncio.run(
        p3m.Phase3MCaseService.execute_sealed_blind_validation(
            db=db,
            user_id=str(uuid.uuid4()),
            candidate_setup_id="SETUP-P3M-CAND-02",
        )
    )
    return result, db


def _alternating(n: int = 700):
    """+-1 samples: mean 0, so the total sum of squares is exactly n and R^2 = 1 - rmse^2."""
    return np.array([1.0 if i % 2 == 0 else -1.0 for i in range(n)])


def test_a_flat_holdout_refuses_instead_of_passing(monkeypatch, tmp_path):
    """The whole defect: a window with no variance used to come back PASSED on a literal."""
    result, db = _run_validation(monkeypatch, tmp_path, np.zeros(700), base_rmse=0.5, cand_rmse=0.4)

    assert result["gate_verdict"] == "FAILED", "a gate that cannot evaluate opened"
    assert result["candidate_holdout_r2"] is None, "a refused R^2 must not carry a stand-in number"
    assert result["baseline_holdout_r2"] is None
    assert result["gate_refusal"], "the refusal must say why it refused"
    assert "flat" in result["gate_refusal"]
    assert "0.8045" not in str(result), "the old stand-in figure must not appear anywhere in the response"

    record = db.added[-1]
    assert record.gate_verdict == "FAILED"
    assert record.holdout_r2 is None


def test_a_good_holdout_still_passes(monkeypatch, tmp_path):
    """The gate must keep opening for a fit that earns it: R^2 = 1 - rmse^2 on +-1 samples."""
    cand_rmse = 0.4
    expected_cand_r2 = 1.0 - cand_rmse ** 2  # 0.84
    result, db = _run_validation(monkeypatch, tmp_path, _alternating(), base_rmse=0.5, cand_rmse=cand_rmse)

    assert result["gate_verdict"] == "PASSED"
    assert result["candidate_holdout_r2"] == pytest.approx(expected_cand_r2, abs=1e-9)
    assert result["gate_refusal"] is None
    assert db.added[-1].holdout_r2 == pytest.approx(expected_cand_r2, abs=1e-9)


def test_a_poor_holdout_fails_with_the_number_it_earned(monkeypatch, tmp_path):
    """A computed but insufficient R^2 fails on the number, not on an absence."""
    cand_rmse = 0.8
    expected_cand_r2 = 1.0 - cand_rmse ** 2  # 0.36, below the 0.70 threshold
    result, db = _run_validation(monkeypatch, tmp_path, _alternating(), base_rmse=0.9, cand_rmse=cand_rmse)

    assert result["gate_verdict"] == "FAILED"
    assert result["candidate_holdout_r2"] == pytest.approx(expected_cand_r2, abs=1e-9)
    assert result["gate_refusal"] is None


def test_the_gate_opens_and_closes_around_its_own_threshold():
    """The boundary the gate uses is its own constant, not a number copied into the call site.

    On +-1 samples R^2 is exactly 1 - rmse^2, so an rmse just inside the threshold and one just
    outside it bracket the decision without this test hard-coding the threshold value.
    """
    threshold = p3m.Phase3MCaseService.HOLDOUT_R2_THRESHOLD
    rmse_above = float(np.sqrt(max(0.0, 1.0 - (threshold + 0.01))))
    rmse_below = float(np.sqrt(max(0.0, 1.0 - (threshold - 0.01))))
    yaw = _alternating()

    above = p3m.Phase3MCaseService.evaluate_holdout_gate(yaw, base_rmse=1.0, cand_rmse=rmse_above)
    below = p3m.Phase3MCaseService.evaluate_holdout_gate(yaw, base_rmse=1.0, cand_rmse=rmse_below)

    assert above["cand_r2"] > threshold > below["cand_r2"]
    assert above["gate_verdict"] == "PASSED"
    assert below["gate_verdict"] == "FAILED"
    assert above["refusal"] is None and below["refusal"] is None, "a scored run is not a refused one"
