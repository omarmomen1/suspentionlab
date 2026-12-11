"""The decision card's copy test reads its numbers from a captured solver run.

frontend/tests/decisionWording.test.ts builds the card's facts from
frontend/tests/fixtures/quarterCarDefaultRun.json. That fixture is only worth something
if it is still what the solver produces, so this re-runs the model with the payload the
fixture records and fails when the numbers have moved. Without it a physics change would
leave the card asserting yesterday's output.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from suspensionlab.physics.quarter_car import (
    QuarterCarParams,
    RoadProfile,
    run_quarter_car_analysis,
)

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "frontend"
    / "tests"
    / "fixtures"
    / "quarterCarDefaultRun.json"
)

CARD_FIELDS = (
    "f_n_s",
    "zeta_s",
    "rms_body_accel_wk",
    "rms_body_accel",
    "peak_susp_travel",
    "rms_tire_load",
)


def test_card_fixture_is_what_the_solver_produces() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    recorded = data["_provenance"]

    results = run_quarter_car_analysis(
        QuarterCarParams(**recorded["params"]),
        RoadProfile(**recorded["profile"]),
    )

    for field in CARD_FIELDS:
        assert getattr(results, field) == pytest.approx(data[field], rel=1e-9), (
            f"{field} moved: the card fixture says {data[field]}, the solver now gives "
            f"{getattr(results, field)}. Regenerate the fixture from a fresh run."
        )
