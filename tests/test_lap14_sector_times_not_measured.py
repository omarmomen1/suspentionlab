"""The 14-DOF run payload must not present a divided lap as sector times.

The frozen solver does not measure sectors: dynamic_lap_sim.py sets
``sec_times = [total_time / n_sec] * n_sec``, so the values it returns are the
lap time split into equal parts and echoed back. The API used to pass those
through under the name ``sector_times_s``, which reads as measured splits to
every consumer.

The solver file is frozen, so the fix belongs at the API boundary: a
DynamicLapResult no longer carries sector fields in its serialised payload.
QSS lap results do measure their sectors and keep them.
"""

from __future__ import annotations

import numpy as np

from suspensionlab.backend.api.routes.lap_sim_routes import _result_to_dict
from suspensionlab.physics.dynamic_lap_sim import DynamicLapResult


class _FakeDynamic(DynamicLapResult):
    """A DynamicLapResult whose to_dict carries the fabricated sector field."""

    def __init__(self) -> None:  # noqa: D107 - deliberately does not call super()
        self.lap_completed = True

    def to_dict(self):
        return {
            "status": "success",
            "model_version": "dynamic-transient-14dof-v3.2",
            "lap_completed": True,
            "total_time_s": 9.63,
            "sector_times_s": [3.21, 3.21, 3.21],
            "sector_times": [3.21, 3.21, 3.21],
        }


class _FakeQss:
    """A QSS result, whose sector times are measured by the lap engine."""

    lap_completed = True
    solver_converged = True
    solver_warnings: list = []
    model_version = "qss-v1"
    total_time = 110.0
    sector_times = [36.1, 37.4, 36.5]
    max_speed_kmh = 250.0
    min_speed_kmh = 90.0
    avg_speed_kmh = 200.0
    energy_used_kj = 1200.0
    avg_power_kw = 180.0
    terminal_velocity_kmh = 260.0
    arb_balance = 0.5
    distances = np.array([0.0, 1.0])
    speeds = np.array([10.0, 20.0])
    lateral_g = np.array([0.0, 1.0])
    longitudinal_g = np.array([0.0, 0.5])
    curvatures = np.array([0.0, 0.01])
    gear_number = np.array([3.0, 3.0])
    drive_force_n = np.array([100.0, 200.0])
    aero_downforce_n = np.array([10.0, 20.0])
    aero_drag_n = np.array([5.0, 6.0])
    wheel_loads_n = np.zeros((4, 2))
    pitch_deg = np.zeros(2)
    roll_deg = np.zeros(2)
    ride_height_front = np.zeros(2)
    ride_height_rear = np.zeros(2)
    tire_utilization_x = np.zeros(0)
    tire_utilization_y = np.zeros(0)
    tire_utilization_combined = np.zeros(0)
    ax_available = np.zeros(0)
    ay_available = np.zeros(0)
    ggv_speeds = np.zeros(0)
    ggv_ay_max = np.zeros(0)
    ggv_ax_accel = np.zeros(0)
    ggv_ax_brake = np.zeros(0)
    ers_soc = np.zeros(0)
    tire_temp_fl = np.zeros(0)


def test_dynamic_payload_has_no_sector_fields():
    out = _result_to_dict(_FakeDynamic())
    assert "sector_times_s" not in out
    assert "sector_times" not in out
    # the real numbers are untouched
    assert out["total_time_s"] == 9.63


def test_qss_payload_keeps_measured_sector_times():
    out = _result_to_dict(_FakeQss())
    assert out["sector_times_s"] == [36.1, 37.4, 36.5]
