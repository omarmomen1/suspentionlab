"""Every audit artifact must say which numeric stack produced its numbers.

Thirteen audit pins stopped reproducing between 2026-12-04 and 2026-12-07 while the source
tree and the dataset were byte-identical to the commit that recorded them. Nothing had
recorded which Python, numpy, pandas, scipy or numba was in the room, so there was no way to
tell a model change from a library change. These tests keep that record from being dropped.

The stack is also the one place a real difference between environments shows up: numba is an
optional accelerator with a pure-Python fallback, so a machine without it runs different code
and can produce different floating-point results from the same source.
"""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import numpy as np
import pytest

from suspensionlab.numeric_stack import STACK_KEY, describe, numeric_stack, stamped, write_json

TRACKED = ("numpy", "pandas", "scipy", "numba")

REPO_ROOT = Path(__file__).resolve().parent.parent

#: Files that write an audit artifact. A new writer that forgets to stamp belongs here.
ARTIFACT_WRITERS = (
    "scripts/run_phase3f1_audit.py",
    "scripts/run_phase3h1_audit.py",
    "scripts/run_phase3h42_audit.py",
    "scripts/run_phase3h43_audit.py",
    "src/suspensionlab/backend/services/phase3k1_case_service.py",
)


def test_the_stack_reports_the_interpreter_that_is_running():
    stack = numeric_stack()
    assert stack["python"] == platform.python_version()
    assert stack["python_full"] == sys.version.split()[0]
    assert stack["implementation"] == platform.python_implementation()
    assert stack["numpy"] == np.__version__


def test_the_stack_names_every_package_that_can_move_a_float():
    stack = numeric_stack()
    for name in TRACKED:
        assert name in stack, f"{name} is missing from the numeric stack record"
        assert stack[name], f"{name} has an empty version"
    # An absent optional package is a fact worth recording, never an exception.
    assert all(isinstance(value, str) for value in stack.values())


def test_stamping_never_overwrites_a_recorded_stack():
    recorded = {"numeric_stack": {"python": "3.11.9", "numpy": "2.2.6"}}
    assert stamped(dict(recorded))[STACK_KEY]["python"] == "3.11.9"
    fresh = stamped({})
    assert fresh[STACK_KEY]["python"] == platform.python_version()


def test_stamping_leaves_a_non_mapping_alone():
    assert stamped([1, 2, 3]) == [1, 2, 3]


def test_write_json_puts_the_stack_in_the_file(tmp_path):
    target = tmp_path / "artifact.json"
    write_json(target, {"value": 1.0}, indent=2)
    written = json.loads(target.read_text(encoding="utf-8"))
    assert written["value"] == 1.0
    assert written[STACK_KEY]["numpy"] == np.__version__


def test_describe_is_one_line():
    line = describe()
    assert "\n" not in line
    assert line.startswith("python ")


@pytest.mark.parametrize("relative_path", ARTIFACT_WRITERS)
def test_every_artifact_writer_stamps_its_artifact(relative_path):
    source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
    assert "stamped(" in source, (
        f"{relative_path} writes an artifact without stamping the numeric stack into it. "
        "A number whose stack is unrecorded cannot be reproduced or defended."
    )
