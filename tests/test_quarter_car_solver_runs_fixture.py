"""The quarter-car test fixtures are solver output, not typed numbers.

frontend/tests/fixtures/quarterCarSolverRuns.json is read by the frontend tests that pin
numbers the app shows (the state-space card rows and the export completion toast). This
re-runs every recorded case through the model and fails if a field has moved, so a physics
change cannot leave those pins asserting yesterday's output.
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
    / "quarterCarSolverRuns.json"
)

FIELDS = (
    "f_n_s",
    "f_n_u",
    "zeta_s",
    "zeta_u",
    "omega_n_s",
    "k_w",
    "rms_body_accel",
    "rms_body_accel_wk",
    "peak_susp_travel",
    "rms_tire_load",
)


def _cases():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [(name, case) for name, case in data.items() if name != "_provenance"]


@pytest.mark.parametrize("name,case", _cases())
def test_recorded_run_is_what_the_solver_produces(name: str, case: dict) -> None:
    results = run_quarter_car_analysis(
        QuarterCarParams(**case["params"]),
        RoadProfile(**case["profile"]),
    )

    for field in FIELDS:
        recorded = case[field]
        actual = getattr(results, field, None)
        if recorded is None:
            assert actual is None, (
                f"{name}.{field}: the fixture says the run reported nothing, the solver now "
                f"reports {actual}. Regenerate the fixture from a fresh run."
            )
            continue
        assert actual is not None, f"{name}.{field}: the solver no longer reports this field"
        assert actual == pytest.approx(recorded, rel=1e-9), (
            f"{name}.{field} moved: the fixture says {recorded}, the solver now gives {actual}. "
            f"Regenerate the fixture from a fresh run."
        )
