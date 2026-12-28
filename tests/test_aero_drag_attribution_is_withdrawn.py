"""The aero drag attribution is withdrawn, and this guard can fail.

The drag force in the Phase 3H baseline is computed from dataclass defaults in
suspension_aero_coupling.py (cl_base 3.2, cd_base 1.1, frontal_area 1.6 m2 at :317-320) with no
citation, no table and no test data behind them, and this repository holds no measurement of the
car's drag. Both audit ledgers classified it PRIMARY CONTRIBUTOR until 2026-12-14, which told a
reader that aerodynamic drag caused the velocity discrepancy in the car.

The classification now lives in the audit scripts as a function rather than only in the gitignored
artifacts those scripts write, so this asserts it without the licensed Stanford dataset, without
running the simulation and without any generated file. That matters: the tests that read the
artifacts are skipped wherever no producer has run, so on their own they cannot fail.
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(script_name: str):
    path = ROOT / "scripts" / f"{script_name}.py"
    spec = importlib.util.spec_from_file_location(script_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_phase3h_aero_drag_is_not_classed_as_a_contributor():
    module = _load("run_phase3h_forensic")
    classification = module.build_contributor_classification()

    aero = classification["aerodynamic_drag"]
    assert aero["classification"] == "NOT SUPPORTED", (
        "aerodynamic drag is back to being a contributor; the drag force in this run is an assumed "
        "term with no citation and no measurement behind it. See "
        "docs/phase3h_longitudinal_forensic_report.md section 6."
    )
    assert "assumed" in aero["justification"] or "no citation" in aero["justification"]

    # Not vacuous: the entries that ARE supported stay supported, so this cannot pass by
    # flattening the whole matrix.
    assert classification["powertrain_drive_torque"]["classification"] == "PRIMARY CONTRIBUTOR"
    assert classification["road_grade_gravity"]["classification"] == "PRIMARY CONTRIBUTOR"


def test_phase3h1_aero_drag_is_not_classed_as_a_contributor():
    module = _load("run_phase3h1_audit")
    classification = module.build_contributor_classification(1.715, 38.3)

    aero = classification["aerodynamic_drag"]
    assert aero["classification"] == "NOT_SUPPORTED", (
        "aerodynamic drag is back to being a contributor in the Phase 3H.1 ledger. See "
        "docs/phase3h1_validation_status.md section 3."
    )
    assert "no citation" in aero["justification"] or "assumed" in aero["justification"]

    # The derived gear-correction figures are passed in, not typed: they must appear in the entry
    # that uses them, or the function is ignoring its arguments.
    gear = classification["transmission_gear_clamping_discrepancy"]
    assert gear["classification"] == "PRIMARY_CONTRIBUTOR"
    assert "1.715 m/s" in gear["justification"]
    assert "38.3%" in gear["justification"]


def test_the_disclosure_names_the_drag_coefficients_it_rests_on():
    """The document whose job is to say what the model assumes has to name the drag assumptions."""
    doc = (ROOT / "docs" / "phase3h_aero_model_disclosure.md").read_text(encoding="utf-8")
    served = (ROOT / "frontend" / "content" / "aero-model-disclosure.md").read_text(encoding="utf-8")

    for text in (doc, served):
        assert "`cd_base`" in text, "the disclosure does not name cd_base"
        assert "`frontal_area`" in text, "the disclosure does not name frontal_area"
        assert "dCD/d(mean ride height)" in text
        assert "dCD/d(yaw)" in text

    assert doc == served, (
        "the served copy of the disclosure has drifted from docs/phase3h_aero_model_disclosure.md"
    )
