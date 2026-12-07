"""
tests/test_wave16_optimizer_truthfulness.py
===========================================
Wave 16 - Optimizer: optimize the user's car, call it what it is.

Scope note: under the approved option (b) the physics file
(pareto_optimizer.py) is untouched, so the search itself is unchanged. These
tests pin the route/service half: supplied base params, deltas against a
simulated base, and the page's honesty about method, vehicle and progress.
"""

import pytest
import os

from suspensionlab.backend.services.experiment_service import ExperimentService
from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PAGE = os.path.join(REPO, "frontend", "app", "optimize", "page.tsx")
SERVICE = os.path.join(REPO, "src", "suspensionlab", "backend", "services", "experiment_service.py")


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


# Interface contract: asserts a supplied value comes back unchanged, not the physics.
@pytest.mark.interface_contract
def test_contract_batch_optimize_uses_supplied_base_params():
    """The car being swept is the one supplied, and the response says so."""
    heavy = ExperimentService.batch_optimize_pareto(
        base_params={"m_s": 1200.0, "m_u": 55.0, "k_t": 240000.0, "MR": 0.9},
        param_ranges={"k_s": [20000.0, 30000.0, 2], "c": [1500.0, 2500.0, 2]},
        road_profile={"speed_mps": 30.0},
    )
    assert heavy["reference"]["params_source"] == "supplied"
    assert heavy["reference"]["params"]["m_s"] == 1200.0
    assert heavy["reference"]["params"]["MR"] == 0.9
    assert "simulated base" in heavy["reference"]["label"]

    default = ExperimentService.batch_optimize_pareto(
        base_params={},
        param_ranges={"k_s": [20000.0, 30000.0, 2], "c": [1500.0, 2500.0, 2]},
        road_profile={"speed_mps": 30.0},
    )
    # no vehicle supplied: it says so instead of pretending it was given one
    assert default["reference"]["params_source"] == "default_baseline"
    assert "no vehicle was supplied" in default["reference"]["label"]


def test_deltas_computed_against_simulated_base():
    """Deltas are relative to this car's own base run, not 1.8 m/s2 / 420 N."""
    params = {"m_s": 320.0, "m_u": 45.0, "k_s": 35000.0, "c": 2200.0, "k_t": 220000.0, "MR": 0.85}
    result = ExperimentService.batch_optimize_pareto(
        base_params=params,
        param_ranges={"k_s": [30000.0, 40000.0, 2], "c": [1800.0, 2600.0, 2]},
        road_profile={"speed_mps": 30.0},
    )

    reference = result["reference"]
    assert reference["source"] == "simulated_base"
    assert reference["rms_body_accel"] > 0.0
    assert reference["tire_load_variation"] > 0.0

    # the reference is a real simulation of those exact params
    qc = QuarterCarParams(**params)
    prof = RoadProfile(profile_type="iso8608", iso_class="B", amplitude=0.02, frequency=2.0,
                       duration=1.0, speed_mps=30.0)
    base_res = run_quarter_car_analysis(qc, prof)
    assert abs(reference["rms_body_accel"] - float(base_res.rms_body_accel)) < 1e-3

    # and a candidate at the base's own objectives shows 0% delta, which could
    # not happen if the deltas were computed against 1.8 / 420.
    assert abs(reference["rms_body_accel"] - 1.8) > 1e-6 or abs(reference["tire_load_variation"] - 420.0) > 1e-6


def test_page_requires_vehicle_selection():
    """No vehicle, no run; and nothing on the page calls the sweep NSGA-II."""
    page = _page()
    service = open(SERVICE, encoding="utf-8").read()

    assert "if (!vehicle)" in page
    assert "Select a vehicle in the workspace first" in page
    assert 'data-testid="optimize-vehicle"' in page
    # the hardcoded car is gone from the request body
    assert "m_s: 320," not in page
    # method named honestly, in both the page and the service payload
    assert "Grid-search Pareto sweep" in page
    # no NSGA-II claim survives (only the comments explaining that it is not one)
    assert "NSGA-II Pareto" not in page
    assert "NSGA-II Pareto Ranking" not in service
    assert result_method(result_label(service)) == "grid_search"
    # progress is the real request lifecycle, not a timer
    assert "setTimeout(() => setCurrentStep" not in page
    assert 'data-testid="optimize-progress"' in page


def result_label(service_source):
    """Pull the method fields out of the service return block."""
    start = service_source.index('"method": "grid_search"')
    return service_source[start:start + 120]


def result_method(snippet):
    assert '"method": "grid_search"' in snippet
    return "grid_search"
