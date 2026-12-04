"""The /lap-sim page's FSAE vehicle block must reach LapSimVehicleParams.

frontend/tests/fixtures/lapSimFsaeVehicle.json is the block the page builds for the FSAE EV
profile (frontend/tests/lapSimVehicle.test.ts asserts it equals buildLapSimVehicle output).
The solver's constructor ignores unknown keys without raising, so this checks the values
that actually land on the object.
"""
import json
from pathlib import Path

from suspensionlab.physics.lap_sim import LapSimVehicleParams

FIXTURE = Path(__file__).resolve().parents[1] / "frontend" / "tests" / "fixtures" / "lapSimFsaeVehicle.json"


def test_fsae_geometry_reaches_the_solver():
    vp = LapSimVehicleParams(**json.loads(FIXTURE.read_text()))
    assert vp.mass_kg == 295
    assert vp.wheelbase_m == 1.55
    assert vp.cg_height_m == 0.28
    assert abs(vp.weight_dist_front - 0.75 / 1.55) < 1e-12
    assert vp.track_front_m == 1.22
    assert vp.track_rear_m == 1.20
    assert vp.frontal_area_m2 == 1.05


def test_the_old_names_were_dropped_silently():
    """Documents why the page changed: these three names never reached the solver."""
    vp = LapSimVehicleParams(total_mass=295, wheelbase=1.55, cog_dist_front=0.80, h_cog=0.28)
    assert vp.wheelbase_m == 2.65
    assert vp.cg_height_m == 0.42
    assert vp.track_front_m == 1.62
