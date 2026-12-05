"""Repeatable run of the measured-vehicle check (Part A) so solver numbers are checked against a real car.

This test does not validate anything by itself. It runs
`scripts/validation/measured_vehicle_check.py --part a` against the NHTSA-measured 1998 Civic and asserts:

  1. the check actually runs and produces checks of all three kinds (measured-only, assumed-dependent,
     self-consistency), each carrying its label and, where relevant, its list of ASSUMED inputs;
  2. the facts that hold today still hold;
  3. the set of failing checks is exactly the documented set. A new failure fails this test, and so does a
     documented failure that starts passing: that means a solver number moved and the written findings, not
     this file, have to be updated. This file is not a place to hide a disagreement.

No expected value here is tuned to a solver output, and no check is skipped.

Part B (the Stanford Golf replay) needs a ~200 MB third-party CSV that is never committed, so it stays a
script: `python scripts/validation/measured_vehicle_check.py --part b`.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT_DIR = REPO / "scripts" / "validation"
sys.path.insert(0, str(SCRIPT_DIR))

import measured_vehicle_check as mvc  # noqa: E402

KINDS = {mvc.MEASURED_ONLY, mvc.ASSUMED_DEPENDENT, mvc.SELF_CONSISTENCY}
STATUSES = {"PASS", "FAIL", "INFO"}

# Failing checks as of the first run of this harness, each with the physical reason it fails.
# (solver, check_id) -> why it fails, verified by hand against the solver source.
KNOWN_FAILURES = {
    ("lap_sim.qss", "LS.llt_1g"): (
        "lateral load transfer at 1 g is half the measured static transfer (1959 N vs 3917 N): each wheel must carry "
        "the full dFz so the difference across an axle is 2 dFz, and lap_sim.wheel_loads gives each wheel half of that, "
        "leaving the axle difference at dFz and the one-side transfer halved"
    ),
    ("apexsim", "AX.llt"): (
        "side-to-side transfer at the peak-lateral-g node: on this tree it reads half the measured static transfer "
        "(3046 N vs 6095 N) because ApexSim._corner_loads gives each wheel half of dFz, leaving the axle difference at dFz. "
        "With the convention corrected it still fails, physically: ApexSim's 1.50 g peak exceeds the Civic rollover "
        "threshold t/(2h) = 1.43 g and a_y has no rollover cap, so at wheel lift the tyres hold at most 5608 N against a "
        "5890 N reference (-4.8%)"
    ),
    ("handling_diagram", "HD.front_share"): (
        "static front weight fraction 0.5895 vs measured 0.604 (-2.4%): HandlingParams takes a single "
        "a/b pair from the wheelbase, so it cannot reproduce the measured 0.604 distribution"
    ),
    ("handling_diagram", "HD.kus_band"): (
        "linear understeer gradient 0.62 deg/g sits below the 1-4 deg/g band for a road car; it is set by "
        "the ASSUMED tyre cornering stiffnesses, so it says the assumed tyre set is too stiff, not that "
        "the diagram maths is wrong"
    ),
}


@pytest.fixture(scope="module")
def part_a():
    return mvc.run_part_a()


def _checks(part_a):
    return [c for c in part_a["checks"] if c["status"] != "NOT_TESTABLE"]


def _by_id(part_a):
    return {(c["solver"], c["check_id"]): c for c in _checks(part_a)}


def test_check_runs_and_covers_every_solver(part_a):
    checks = _checks(part_a)
    assert len(checks) >= 45, f"only {len(checks)} checks ran"
    solvers = {c["solver"].split("[")[0].split(".")[0] for c in checks}
    for expected in [
        "inputs", "quarter_car", "half_car", "full_car", "handling_diagram", "handling_model",
        "yaw_dynamics", "lap_sim", "apexsim", "dynamic_14dof",
    ]:
        assert expected in solvers, f"no checks for {expected}"


def test_every_check_is_labelled(part_a):
    for c in _checks(part_a):
        assert c["kind"] in KINDS, c
        assert c["status"] in STATUSES, c
        assert c["physical_check"].strip(), f"no physical check stated for {c['solver']} {c['check_id']}"
        if c["kind"] == mvc.ASSUMED_DEPENDENT and c["status"] != "INFO":
            assert c["assumed_inputs"], (
                f"{c['solver']} {c['check_id']} depends on an assumed input but names none: "
                "an assumed-input result must never read as validated"
            )


def test_measured_inputs_land_in_the_measured_ranges(part_a):
    """The seven vehicle-level inputs the solvers are given are NHTSA-measured values of this car."""
    inputs = [c for c in _checks(part_a) if c["solver"] == "inputs"]
    assert len(inputs) == 7
    for c in inputs:
        assert c["status"] == "PASS", c
        assert c["kind"] == mvc.MEASURED_ONLY, c


def test_self_consistency_has_no_failures(part_a):
    bad = [c for c in _checks(part_a) if c["kind"] == mvc.SELF_CONSISTENCY and c["status"] == "FAIL"]
    assert not bad, [(c["solver"], c["check_id"], c["predicted"], c["reference"]) for c in bad]


def test_lateral_load_transfer_matches_measured_statics_where_it_does(part_a):
    """Static-LLT checks that hold today: full_car and handling_diagram agree with m*g*h/t to 1%."""
    by = _by_id(part_a)
    for key in [("full_car", "FC.llt_1g"), ("handling_diagram", "HD.llt")]:
        c = by[key]
        assert c["status"] == "PASS", c
        assert abs(c["delta"]) < 0.01, c


def test_failing_checks_are_exactly_the_documented_ones(part_a):
    by = _by_id(part_a)
    got = {(c["solver"], c["check_id"]) for c in _checks(part_a) if c["status"] == "FAIL"}
    documented = set(KNOWN_FAILURES)
    new = got - documented
    fixed = documented - got
    assert not new, (
        "new failing check(s), which belong in the written findings: "
        f"{[(k, by[k]['predicted'], by[k]['reference']) for k in sorted(new)]}"
    )
    assert not fixed, (
        "documented failing check(s) now pass, so a solver number moved and the written findings are stale: "
        f"{sorted(fixed)}. Update KNOWN_FAILURES and the findings deliberately; do not just delete the entry."
    )


def test_unmeasurable_areas_are_named_not_silently_skipped(part_a):
    untestable = [c for c in part_a["checks"] if c["status"] == "NOT_TESTABLE"]
    assert untestable, "no area is declared untestable; they must be named, not skipped"
    names = " ".join(c["solver"] + " " + c["physical_check"] for c in untestable).lower()
    for area in ["kinematics", "tyre", "damper", "powertrain", "aero", "optimiser",
                 "per-wheel vertical loads", "skidpad or lap time"]:
        assert area in names, f"{area} is not declared untestable"


def test_coverage_verdict_is_stated(part_a):
    """A green tick must not read as coverage that does not exist: the output names what is measured."""
    cov = part_a["coverage"]
    measured = " ".join(cov["checked_against_a_measured_car"]).lower()
    arithmetic = " ".join(cov["correct_arithmetic_only"]).lower()
    assert "lap_sim lateral load transfer" in measured
    assert "golf replay" in measured
    for expected in ["apexsim skidpad and circuit lap times", "wheel-lift limiter", "not evidence the fix is right"]:
        assert expected in arithmetic, expected
