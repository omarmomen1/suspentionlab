"""ApexSim 2.0: the vehicle-dynamics engine behind SuspensionLab's lap simulation.

The package is self-contained: it does not import the v1 physics package, and
nothing in v1 imports it except the single router mount in
``suspensionlab.backend.api.main``.
"""

from suspensionlab.apexsim.conservation import (  # noqa: F401
    ConservationBudget,
    ConservationEngine,
    CornerTrace,
    TraceSamples,
)
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig, LapResult  # noqa: F401
from suspensionlab.apexsim.rack_kinematics import (  # noqa: F401
    CornerHardpoints,
    Hardpoint,
    RackSweepKinematics,
    reference_front_kinematics,
)
from suspensionlab.apexsim.tire_model import TireModel, reference_tires  # noqa: F401
from suspensionlab.apexsim.track_3d import Track3D, elevation_circuit, flat_skidpad  # noqa: F401
from suspensionlab.apexsim.truth_registry import (  # noqa: F401
    ConfidenceTier,
    Provenance,
    Quantity,
    VehicleTruthManifest,
)

__all__ = [
    "ApexLapEngine",
    "ConfidenceTier",
    "ConservationBudget",
    "ConservationEngine",
    "CornerHardpoints",
    "CornerTrace",
    "Hardpoint",
    "LapConfig",
    "LapResult",
    "Provenance",
    "Quantity",
    "RackSweepKinematics",
    "TireModel",
    "TraceSamples",
    "Track3D",
    "VehicleTruthManifest",
    "elevation_circuit",
    "flat_skidpad",
    "reference_front_kinematics",
    "reference_tires",
]
