"""
tests/test_wave14_lap_sim_truthfulness.py
=========================================
Wave 14 - Lap sim: a diverged solve must never look like a lap time.

Pins:
1. solver_converged comes from the cyclic closure iteration, not a default.
2. The contract and the route carry solver_converged / lap_completed / warnings.
3. A non-converged or incomplete result never serialises a lap time.
The v1 /lap-sim page that showed the banner, the warnings and the model-derived trace label
was removed on 2026-12-27, so the two UI-level assertions that read its source went with it.
The engine-level behaviour below is unchanged and still pinned.
"""

import pytest

from suspensionlab.physics.lap_sim import ClosedLoopSimResult
from suspensionlab.backend.api.routes.lap_sim_routes import _result_to_dict

def _result(**kwargs):
    base = dict(
        lap_time_s=123.456,
        sector_times=[40.0, 42.0, 41.456],
        max_speed_kmh=250.0,
        min_speed_kmh=60.0,
        avg_speed_kmh=150.0,
        max_lat_g=1.8,
        max_long_g=1.2,
        max_braking_g=1.5,
        energy_used_kj=1200.0,
        braking_energy_kj=400.0,
        understeer_pct=55.0,
        power_limited_pct=30.0,
        braking_limited_pct=15.0,
        trace={"s_m": [0.0, 100.0, 200.0], "speed_kmh": [108.0, 115.0, 111.0]},
        ggv_envelope={"speeds_kmh": [100.0], "max_lat_g": [1.8], "max_accel_g": [1.0], "max_brake_g": [1.5]},
        corner_opportunities=[],
        distances=[0.0, 100.0, 200.0],
        speeds=[30.0, 32.0, 31.0],
        lateral_g=[1.0, 1.1, 1.0],
        longitudinal_g=[0.1, 0.0, -0.1],
        curvatures=[0.0, 0.01, 0.0],
        gear_number=[4, 4, 4],
        drive_force_n=[100.0, 100.0, 100.0],
        aero_downforce_n=[10.0, 10.0, 10.0],
        aero_drag_n=[5.0, 5.0, 5.0],
    )
    base.update(kwargs)
    return ClosedLoopSimResult(**base)


def test_solver_converged_false_on_divergent_input():
    """A solve whose closure never closed reports itself as not converged."""
    divergent = _result(
        solver_converged=False,
        lap_completed=True,
        solver_warnings=["Cyclic closure did not converge: |v(0) - v(end)| = 2.4 m/s"],
    )
    contract = divergent.to_contract_dict()
    assert contract["solver_converged"] is False
    assert contract["lap_completed"] is True
    assert contract["solver_warnings"]

    # and the route refuses to hand out a lap time for it
    d = _result_to_dict(divergent)
    assert d["lap_time_s"] is None
    assert d["total_time_s"] is None
    assert d["status"] == "not_converged"
    assert d["solver_converged"] is False
    assert d["solver_warnings"]


def test_contract_includes_converged_completed_warnings():
    """The locked contract exposes all three, for both converged and aborted runs."""
    ok = _result(solver_converged=True, lap_completed=True, solver_warnings=[])
    contract = ok.to_contract_dict()
    assert contract["solver_converged"] is True
    assert contract["lap_completed"] is True
    assert contract["solver_warnings"] == []

    aborted = _result(
        solver_converged=True,
        lap_completed=False,
        solver_warnings=["Solve aborted on physical instability"],
    )
    d = _result_to_dict(aborted)
    assert d["lap_completed"] is False
    assert d["solver_converged"] is False
    assert d["lap_time_s"] is None
    assert d["status"] == "terminated"
