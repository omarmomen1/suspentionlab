"""A Phase 3E deliverable is written whole or not at all.

On 11 December bc5b4e7c removed the producer's copy of the recorded status and left the matrix
writer reading it. The producer raised KeyError at line 750, and because the destination had
already been opened for writing it left `data/phase3e_generalization_matrix.json` truncated at
zero bytes. The file existed, so an existence check passed on nothing at all; three tests in
test_phase3e_blind_validation.py then failed or errored - including test_final_verdict_validity,
the one that would catch a false Phase 3E pass claim, which had not executed since.

That is the failure-as-result shape in its purest form. These tests hold the two halves of the
fix: the status is read from the document rather than carried as a second copy, and a payload
that cannot be built leaves the previous deliverable untouched.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PRODUCER = ROOT / "scripts" / "run_phase3e_blind_validation.py"


def _producer():
    spec = importlib.util.spec_from_file_location("run_phase3e_blind_validation", PRODUCER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_the_recorded_status_comes_from_the_document():
    """The status the matrix carries is the one the documents record, not a copy in the script."""
    producer = _producer()
    status = producer.recorded_historical_status()

    assert status, "the producer read no recorded status from the documents"
    recorded_in_docs = 0
    for name in producer.RECORDED_STATUS_DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        for line in text.splitlines():
            if "as recorded in this document" in line and f"`{status}`" in line:
                recorded_in_docs += 1
    assert recorded_in_docs >= 1, (
        f"the producer returned {status!r}, which no Phase 3E document records"
    )


def test_a_failure_while_building_the_payload_leaves_the_old_file_alone(tmp_path):
    """The write is atomic: a raise before it cannot truncate what was already there."""
    producer = _producer()
    target = tmp_path / "phase3e_generalization_matrix.json"
    target.write_text('{"overall_status": "kept"}', encoding="utf-8")

    # The shape that broke it: opening the destination first and then failing to build the payload.
    def build_then_fail():
        with open(target, "w", encoding="utf-8") as f:  # what the producer used to do
            json.dump({"partial": True}, f)
        raise KeyError("historical_phase3e_status_as_recorded_2026_09_23")

    with pytest.raises(KeyError):
        build_then_fail()
    assert target.read_text(encoding="utf-8") != '{"overall_status": "kept"}', (
        "this probe no longer reproduces the damage the fix exists for: opening the destination "
        "before the payload exists destroys what was there"
    )

    # The fix: build the payload, write a sibling temporary, rename into place. A payload that
    # cannot be serialised fails inside the temporary, so the destination is never touched.
    target.write_text('{"overall_status": "kept"}', encoding="utf-8")
    with pytest.raises(TypeError):
        producer.write_json_atomic(target, {"unserialisable": {1, 2}})
    assert target.read_text(encoding="utf-8") == '{"overall_status": "kept"}', (
        "a failed write left the deliverable truncated"
    )
    assert not list(tmp_path.glob("*.tmp-*")), "the temporary file was left behind by a failed write"

    producer.write_json_atomic(target, {"overall_status": "written"})
    assert json.loads(target.read_text(encoding="utf-8")) == {"overall_status": "written"}
    assert not list(tmp_path.glob("*.tmp-*")), "the temporary file was left behind"


def test_the_producer_does_not_carry_the_status_as_a_literal():
    """bc5b4e7c's rule, restated here so this file fails too if the copy comes back."""
    text = PRODUCER.read_text(encoding="utf-8")
    assert "PASS WITH FINDINGS" not in text, (
        "scripts/run_phase3e_blind_validation.py hardcodes the recorded status again; the "
        "documents are the only place it may live"
    )
