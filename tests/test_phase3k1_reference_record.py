"""Phase 3K.1: the measured residual record, and the two artifacts that quote it.

`data/validation/phase3k1_reference.json` is the one file under `data/` that is
tracked (see .gitignore). It holds the three evidence-bundle R^2 values measured
on the Stanford dataset, together with the commit and the dataset hash they were
measured at. The dataset itself is never shipped, so without this record neither
the case document nor the case test can be checked in CI at all: both were
quoting numbers that nothing in the repo could contradict.

What this file checks, and what it deliberately does not:

  * the document states the measured values. This passes, and fails the moment
    the page drifts from the record again.
  * the case test's constants match the record. This is xfail(strict=True)
    today: it would fail on Vx and yaw, and the reason names the five commits
    that moved the numbers. Strict matters. If someone re-baselines the case
    test to whatever the solver currently prints, this flips to XPASS and fails,
    which forces the decision into a person's hands instead of letting a
    validation assertion quietly become a mirror of the output.

Re-measure with the dataset present, then update the record, the document and
the case test in one commit.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "data" / "validation" / "phase3k1_reference.json"
DOC = ROOT / "docs" / "phase3k1_end_to_end_engineering_case.md"
CASE_TEST = ROOT / "tests" / "test_phase3k1_end_to_end_case.py"

CHANNELS = ("Vx_r2", "yaw_rate_r2", "roll_angle_r2")

_DOC_LINE = re.compile(
    r"Vx R² = (?P<Vx_r2>\d+\.\d+), RMSE = (?P<Vx_rmse>\d+\.\d+) m/s<br/>"
    r"Yaw Rate R² = (?P<yaw_rate_r2>\d+\.\d+), Roll R² = (?P<roll_angle_r2>\d+\.\d+)"
)


@pytest.fixture(scope="module")
def record():
    assert RECORD.exists(), f"Missing measured reference record: {RECORD}"
    return json.loads(RECORD.read_text(encoding="utf-8"))


def _document_values():
    match = _DOC_LINE.search(DOC.read_text(encoding="utf-8"))
    assert match, (
        "the evidence-bundle residual line is not in "
        "docs/phase3k1_end_to_end_engineering_case.md in the expected shape"
    )
    return {name: float(value) for name, value in match.groupdict().items()}


def _case_test_constants():
    """The expected values the case test asserts, read from the test itself."""
    tree = ast.parse(CASE_TEST.read_text(encoding="utf-8"))
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assert):
            continue
        text = ast.unparse(node.test)
        for channel in CHANNELS:
            if f'"{channel}"' not in text or "approx" not in text:
                continue
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Call) and getattr(sub.func, "attr", "") == "approx":
                    try:
                        found[channel] = float(ast.literal_eval(sub.args[0]))
                    except (ValueError, TypeError):
                        pass
    return found


def test_the_document_states_the_measured_residuals(record):
    document = _document_values()
    for channel in CHANNELS:
        assert document[channel] == pytest.approx(record["residuals"][channel], abs=5e-4), (
            f"the case document states {channel} = {document[channel]}, "
            f"the measured record says {record['residuals'][channel]}"
        )
    assert document["Vx_rmse"] == pytest.approx(record["residuals"]["Vx_rmse"], abs=5e-4)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "the case test pins the residuals measured at 6bd1a174 (Vx 0.851, yaw 0.506, roll 0.470). "
        "Five physics fixes since then moved them: 954be36a (aero downforce counted twice), "
        "0e0316af and ef6610de (quasi-static lateral load transfer counted twice), "
        "35cc0f7f (aero ride-height sign), 5eb86298 (CORNER_EXIT closed-loop driver). "
        "Measured at 1fc39d47 they are 0.8823 / 0.6093 / 0.4723, so Vx and yaw fall outside the "
        "test's +/-0.02 band and only roll still passes. Updating those constants to today's output "
        "is a decision for a person, not a fix: when it is made, remove this xfail in the same commit."
    ),
)
def test_the_case_test_constants_match_the_measured_residuals(record):
    constants = _case_test_constants()
    for channel in CHANNELS:
        assert channel in constants, f"could not find the {channel} assertion in the case test"
        assert constants[channel] == pytest.approx(record["residuals"][channel], abs=5e-4), (
            f"the case test asserts {channel} = {constants[channel]}, "
            f"the measured record says {record['residuals'][channel]}"
        )
