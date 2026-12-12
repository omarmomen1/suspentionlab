"""Green has to mean something: nothing outside the work list failed.

The check used to be red on every run because the workflow header declared an allowance of five
new failures while scripts/measured_data_report.py had none. The header was a comment, the code
was the rule, and a permanently red check trains everyone to read past it - which is how a real
regression gets waved through. The allowance is now a named zero, and these cases pin what green
and red mean at the boundary.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import measured_data_report as report  # noqa: E402  (path set above)


def _known(n: int = 1) -> list[dict]:
    return [
        {"id": f"tests/test_x.py::test_{i}", "category": "unclassified", "pinned": "", "measured": "", "note": ""}
        for i in range(n)
    ]


def test_a_run_that_matches_the_list_is_green():
    known = _known()
    _head, verdict, _md = report.render({}, known, known, [], [], [])
    assert verdict == "ok"


def test_one_unlisted_failure_is_red():
    # This is also the pin on the allowance: if it were ever widened above zero, a single
    # unlisted failure would stop turning the check red, and this case would fail.
    known = _known()
    _head, verdict, md = report.render({}, known, known, ["tests/test_y.py::test_new"], [], [])
    assert verdict == "attention"
    assert "test_new" in md


def test_a_listed_test_that_now_passes_is_red():
    known = _known()
    _head, verdict, _md = report.render({}, known, known, [], known, [])
    assert verdict == "attention"


def test_a_listed_test_that_did_not_run_is_red():
    known = _known()
    _head, verdict, _md = report.render({}, known, known, [], [], known)
    assert verdict == "attention"
