"""The audit harnesses use a stdlib hand calculation of camber as their expected value.
This pins that calculation to the Python reference backend, so the reference cannot drift."""
import pytest

from suspensionlab.physics.kinematics_facade import PythonReferenceBackend

pytest.importorskip("numpy")
import sys, pathlib  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "scripts"))
from _hand_kinematics import hand_camber_deg  # noqa: E402

HP = {
    "chassis_upper_front": [100.0, 400.0, 400.0], "chassis_upper_rear": [-100.0, 400.0, 400.0],
    "upright_upper": [0.0, 600.0, 450.0],
    "chassis_lower_front": [100.0, 300.0, 200.0], "chassis_lower_rear": [-100.0, 300.0, 200.0],
    "upright_lower": [0.0, 600.0, 200.0],
    "chassis_tie_rod": [100.0, 300.0, 300.0], "upright_tie_rod": [100.0, 600.0, 300.0],
    "wheel_center": [0.0, 650.0, 330.0],
}


@pytest.mark.parametrize("dz", [-25.0, -20.0, 0.0, 20.0, 25.0])
def test_hand_camber_matches_reference_backend(dz):
    ref = float(PythonReferenceBackend().solve_single(HP, dz_mm=dz).camber_deg)
    assert hand_camber_deg(HP, dz) == pytest.approx(ref, abs=1e-3)


def test_camber_goes_negative_in_bump_for_a_short_upper_arm():
    assert hand_camber_deg(HP, 20.0) < 0 < hand_camber_deg(HP, -20.0)
