"""The measured-data report must exit non-zero on its own verdict.

`measured_data_report.py` already decided between "ok" and "attention": attention when a failing
test is not on the work list (NEW), when a listed test now passes (FIXED), or when a listed test did
not run (NOT RUN). It then returned 0 whatever it decided, so the only thing that turned that
verdict into a red was a shell conditional in the workflow. A verdict a script computes and then
discards cannot be exercised, cannot be tested, and is not a check.

Both directions are asserted here. A test that only proved the red would pass just as well against a
script that always returns 1, which is the failure this is meant to catch.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "measured_data_report.py"

LISTED = "tests/test_listed_thing.py::test_still_failing"
UNLISTED = "tests/test_unlisted_thing.py::test_nobody_looked_at"
NOW_PASSING = "tests/test_listed_thing.py::test_fixed_since"


def _junit(tmp: Path, cases) -> Path:
    """cases: (module, name, status) with status one of failed/passed/skipped."""
    body = []
    for module, name, status in cases:
        inner = {
            "failed": "<failure message='boom'/>",
            "skipped": "<skipped/>",
            "passed": "",
        }[status]
        body.append(
            f"<testcase classname='{module}' name='{name}'>{inner}</testcase>"
        )
    xml = (
        "<?xml version='1.0'?><testsuites><testsuite name='pytest'>"
        + "".join(body)
        + "</testsuite></testsuites>"
    )
    p = tmp / "junit.xml"
    p.write_text(xml, encoding="utf-8")
    return p


def _worklist(tmp: Path, ids) -> Path:
    entries = [
        {"id": i, "category": "unclassified", "pinned": "", "measured": "", "note": ""}
        for i in ids
    ]
    p = tmp / "worklist.json"
    p.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return p


def _run(tmp: Path, junit: Path, worklist: Path):
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "report",
            "--junit",
            str(junit),
            "--worklist",
            str(worklist),
            "--summary-out",
            str(tmp / "summary.md"),
        ],
        capture_output=True,
        text=True,
    )


def test_unlisted_failure_exits_non_zero(tmp_path):
    junit = _junit(
        tmp_path,
        [
            ("tests.test_listed_thing", "test_still_failing", "failed"),
            ("tests.test_unlisted_thing", "test_nobody_looked_at", "failed"),
        ],
    )
    worklist = _worklist(tmp_path, [LISTED])
    # An exit code is a status, not a measurement: assert on returncode so the numeric-assertion
    # classifier reads it as structural, the same way it reads status_code.
    assert _run(tmp_path, junit, worklist).returncode == 1


def test_listed_failures_only_exits_zero(tmp_path):
    junit = _junit(
        tmp_path,
        [("tests.test_listed_thing", "test_still_failing", "failed")],
    )
    worklist = _worklist(tmp_path, [LISTED])
    assert _run(tmp_path, junit, worklist).returncode == 0


def test_listed_test_that_now_passes_exits_non_zero(tmp_path):
    junit = _junit(
        tmp_path,
        [
            ("tests.test_listed_thing", "test_still_failing", "failed"),
            ("tests.test_listed_thing", "test_fixed_since", "passed"),
        ],
    )
    worklist = _worklist(tmp_path, [LISTED, NOW_PASSING])
    assert _run(tmp_path, junit, worklist).returncode == 1
