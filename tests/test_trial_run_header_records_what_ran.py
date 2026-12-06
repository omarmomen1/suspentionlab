"""The trial run header must record the versions that actually ran.

The trial seed wrote solver_version "scipy-1.11" into every run it created. The SciPy that
executes the model is whatever is installed, and the platform records its own software and
physics versions from constants everywhere else. A run record is the thing a team points at
when it has to reproduce a result, so a literal version string in it is a false claim about
what produced the numbers.
"""
import scipy

from suspensionlab.backend.services.run_artifacts import PHYSICS_VERSIONS, SOFTWARE_VERSION
from suspensionlab.backend.services.trial_service import _trial_run_versions


def test_the_solver_version_is_the_scipy_that_is_installed():
    assert _trial_run_versions()["solver_version"] == f"scipy-{scipy.__version__}"


def test_the_solver_version_is_not_the_old_literal():
    assert _trial_run_versions()["solver_version"] != "scipy-1.11"


def test_the_software_and_physics_versions_are_the_platform_constants():
    header = _trial_run_versions()
    assert header["software_version"] == SOFTWARE_VERSION
    assert header["physics_version"] == PHYSICS_VERSIONS["quarter_car"]
