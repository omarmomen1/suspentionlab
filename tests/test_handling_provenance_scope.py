"""What /handling reports, and what it does not report.

The coverage matrix reads as though the half-car solve feeds the handling
numbers. It does not. The handling diagram, the dynamic scenarios and the
setup comparison all come from the handling model
(``suspensionlab.physics.handling_model`` via ``handling_analysis`` and the
bounded sweep wrapper), and no half-car quantity reaches them: the half car is
the pitch plane (heave, pitch, two wheel hops), while the handling numbers are
a yaw/roll plane model with Pacejka tires and an axle load-transfer
decomposition.

So there is no half-car solve to compare /handling against. What can be pinned
is the boundary itself, in both directions:

* the handling path must not import or call the half-car model, and
* a half-car solve running with any parameters must leave the handling output
  bit-identical, so a future rewire cannot arrive silently.

The frontend side is pinned too: the handling page must call the handling
endpoints, never /simulate/half-car. If any of these fail, the claim about
where the handling numbers come from has changed and needs re-deciding rather
than patching the test.
"""
import ast
from pathlib import Path

import pytest

from suspensionlab.physics.half_car import HalfCarParams, RoadProfile, run_half_car_analysis
from suspensionlab.physics.handling_analysis import build_handling_provenance
from suspensionlab.physics.handling_diagram_bounded import compute_handling_diagram_bounded
from suspensionlab.physics.handling_model import HandlingParams

ROOT = Path(__file__).resolve().parents[1]

HANDLING_MODULES = [
    ROOT / "src/suspensionlab/physics/handling_analysis.py",
    ROOT / "src/suspensionlab/physics/handling_model.py",
    ROOT / "src/suspensionlab/physics/handling_diagram_bounded.py",
    ROOT / "src/suspensionlab/backend/api/routes/simulate/handling.py",
]


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize("path", HANDLING_MODULES, ids=lambda p: p.name)
def test_handling_path_does_not_import_the_half_car(path):
    imported = _imported_modules(path)
    offenders = sorted(n for n in imported if "half_car" in n.lower())
    assert not offenders, (
        f"{path.name} now reaches the half-car model via {offenders}. The handling "
        "numbers were documented and pinned as coming from the handling model only; "
        "if that wiring is intentional, the provenance claim on /handling and the "
        "coverage matrix both need updating first."
    )


def test_handling_route_imports_the_handling_physics():
    """The other half of the boundary: the numbers do come from the handling
    modules, so the guard above is not protecting an empty path."""
    imported = _imported_modules(ROOT / "src/suspensionlab/backend/api/routes/simulate/handling.py")
    assert "suspensionlab.physics.handling_analysis" in imported
    assert "suspensionlab.physics.handling_diagram_bounded" in imported
    assert "suspensionlab.physics.handling_model" in imported


def test_handling_provenance_names_the_handling_solver():
    prov = build_handling_provenance()
    versions = prov["solver_versions"]
    assert "handling_dynamics" in versions, versions
    flattened = " ".join(f"{k} {v}" for k, v in versions.items()).lower()
    assert "half" not in flattened and "4-dof" not in flattened, flattened


def test_a_half_car_solve_cannot_change_the_handling_output():
    """Run the handling diagram, run half-car solves with parameters far from
    the handling setup, run the handling diagram again: identical output."""
    handling = HandlingParams()
    before = compute_handling_diagram_bounded(p=handling, speed_kph=100.0, max_ay_g=1.30, n_points=20)

    for overrides in (
        dict(m_s=900.0, k_sf=20000.0, k_sr=45000.0),
        dict(m_s=2400.0, k_sf=80000.0, k_sr=60000.0, I_y=4200.0),
    ):
        base = dict(
            m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0,
            k_sf=35000.0, k_sr=35000.0, c_f=2500.0, c_r=2500.0,
            k_tf=250000.0, k_tr=250000.0, L=2.6, a=1.3, b=1.3, speed_mps=20.0,
        )
        base.update(overrides)
        run_half_car_analysis(HalfCarParams(**base), RoadProfile(profile_type="bump", amplitude=0.03, duration=1.0))

    after = compute_handling_diagram_bounded(p=handling, speed_kph=100.0, max_ay_g=1.30, n_points=20)
    assert before["kus_linear_deg_per_g"] == after["kus_linear_deg_per_g"]
    assert before["ay_peak_g"] == after["ay_peak_g"]
    assert len(before["points"]) == len(after["points"])
    for a, b in zip(before["points"], after["points"]):
        assert a["delta_steer_deg"] == b["delta_steer_deg"]
        assert a["ay_g"] == b["ay_g"]


def test_handling_page_calls_the_handling_endpoints_only():
    """The page's numbers arrive from HandlingApi. It must not start reading a
    half-car solve, which would put two different models behind one screen."""
    source = (ROOT / "frontend/app/handling/page.tsx").read_text(encoding="utf-8")
    assert "simulate/half-car" not in source
    assert "getHandlingDiagram" in source
    assert "runHandlingScenario" in source
    assert "compareHandlingSetups" in source
