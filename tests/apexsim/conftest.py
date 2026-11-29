"""Shared fixtures for the ApexSim 2.0 proof suite."""

import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import (
    CornerHardpoints,
    Hardpoint,
    RackSweepKinematics,
    reference_front_corner,
    reference_front_kinematics,
)
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import elevation_circuit, flat_skidpad


@pytest.fixture(scope="session")
def tires():
    return reference_tires()


@pytest.fixture(scope="session")
def fsae_manifest():
    return vehicle_presets()["preset-fsae-300kg"]


@pytest.fixture(scope="session")
def gt3_manifest():
    return vehicle_presets()["preset-gt3-1300kg"]


@pytest.fixture(scope="session")
def skidpad():
    return flat_skidpad()


@pytest.fixture(scope="session")
def circuit():
    return elevation_circuit()


@pytest.fixture(scope="session")
def rack():
    return reference_front_kinematics()


@pytest.fixture(scope="session")
def fsae_engine(skidpad, tires, rack):
    tire = tires["ref-fsae-10in-slick"]
    return ApexLapEngine(skidpad, tire, tire, rack, LapConfig())


@pytest.fixture(scope="session")
def circuit_engine(circuit, tires, rack):
    tire = tires["ref-fsae-10in-slick"]
    return ApexLapEngine(circuit, tire, tire, rack, LapConfig())


@pytest.fixture()
def parallel_arm_corner():
    """Equal-length, horizontal wishbones: instant centre at infinity, RC on the ground."""
    return CornerHardpoints(
        lower_inner_front=Hardpoint(0.2, 0.2, 0.15),
        lower_inner_rear=Hardpoint(-0.2, 0.2, 0.15),
        lower_outer=Hardpoint(0.0, 0.65, 0.15),
        upper_inner_front=Hardpoint(0.2, 0.2, 0.45),
        upper_inner_rear=Hardpoint(-0.2, 0.2, 0.45),
        upper_outer=Hardpoint(0.0, 0.65, 0.45),
        tie_rod_inner=Hardpoint(-0.1, 0.32, 0.25),
        tie_rod_outer=Hardpoint(-0.15, 0.58, 0.23),
        wheel_center=Hardpoint(0.0, 0.70, 0.32),
        contact_patch=Hardpoint(0.0, 0.74, 0.0),
        spring_chassis=Hardpoint(0.0, 0.30, 0.60),
        spring_lower=Hardpoint(0.0, 0.45, 0.15),
        bumpstop_contact=Hardpoint(0.0, 0.35, 0.30),
    )
