"""A result hash taken over the run's raw output is not evidence that the report payload moved.

Rows written before the writer hashed what it stores carry result_hash = the hash of the
simulation run's raw solver output, while the result column holds the hydrated report payload,
which is a different and smaller dict. The reader recomputes the hash of what is stored, so the
two disagree, and until now that disagreement was reported as tampering to whoever opened the
link: status verified, tamper detected, signature invalid.

The column cannot be checked against this payload, and that is a different statement from "the
payload moved". It is recognised from two stored values and nothing else: when the column equals
the result_hash on the row's own simulation run, it was taken over that run's output. No stored
byte is rewritten and no hash is recomputed.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from suspensionlab.backend.api.routes.share_routes import get_shared_report
from suspensionlab.backend.database.models.shared_report import SharedReport
from suspensionlab.backend.security.audit import canonical_hash

PROFILE = {"profile_type": "standard_step_75mm"}
PARAMS = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}
RAW_RESULT = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "ddz_s": [0.0, 0.2, 0.0, -0.2, 0.0],
    "rms_body_accel": 0.421,
}
# What hydration stores: a different, curated dict, not the raw solver output.
HYDRATED_RESULT = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "rms_body_accel": 0.421,
    "rms_susp_travel": None,
    "peak_susp_travel": None,
}


class _FakeDb:
    """Serves the report row, then the run's result hash, in the order the reader asks."""

    def __init__(self, report, run_result_hash):
        self._report = report
        self._run_result_hash = run_result_hash
        self.executed = 0

    async def execute(self, *args, **kwargs):
        self.executed += 1
        holder = MagicMock()
        if self.executed == 1:
            holder.scalar_one_or_none.return_value = self._report
        elif self.executed == 2:
            holder.scalar_one_or_none.return_value = None  # the view-count update
        else:
            holder.scalar_one_or_none.return_value = self._run_result_hash
        return holder

    async def commit(self):
        return None

    async def rollback(self):
        return None

    async def refresh(self, obj):
        return None


def _row(**overrides) -> SharedReport:
    fields = dict(
        token=str(uuid.uuid4()),
        simulation_type="quarter_car",
        params=dict(PARAMS),
        result=dict(HYDRATED_RESULT),
        title="Test Report",
        notes="",
        # The old writer's stamps: params over the input hash, result over the run's raw output.
        params_hash=canonical_hash(PROFILE),
        input_hash=canonical_hash(PROFILE),
        result_hash=canonical_hash(RAW_RESULT),
        artifact_hash="a" * 64,
        provenance="verified",
        simulation_id=uuid.uuid4(),
        is_public=True,
        created_at=datetime.now(timezone.utc),
    )
    fields.update(overrides)
    return SharedReport(**fields)


@pytest.mark.asyncio
async def test_a_result_hash_taken_over_the_run_output_is_unproven_not_tampered():
    row = _row()
    resp = await get_shared_report(
        token=row.token, db=_FakeDb(row, run_result_hash=canonical_hash(RAW_RESULT))
    )

    assert resp.provenance.tamper_detected is False
    # Both columns were stamped over other values, so the payload cannot prove itself.
    assert resp.provenance.status == "unverified_legacy_payload"


@pytest.mark.asyncio
async def test_the_result_column_alone_is_recognised_on_its_own():
    row = _row(params_hash=canonical_hash(PARAMS))  # params are stamped correctly
    resp = await get_shared_report(
        token=row.token, db=_FakeDb(row, run_result_hash=canonical_hash(RAW_RESULT))
    )

    assert resp.provenance.tamper_detected is False
    assert resp.provenance.status == "unverified_legacy_result"


@pytest.mark.asyncio
async def test_a_result_hash_that_matches_no_run_is_still_tampering():
    row = _row()
    resp = await get_shared_report(
        token=row.token, db=_FakeDb(row, run_result_hash=canonical_hash({"something": "else"}))
    )

    assert resp.provenance.tamper_detected is True
    assert resp.provenance.status == "verified"


@pytest.mark.asyncio
async def test_a_row_with_no_run_to_compare_against_is_still_tampering():
    row = _row()
    resp = await get_shared_report(token=row.token, db=_FakeDb(row, run_result_hash=None))

    assert resp.provenance.tamper_detected is True


@pytest.mark.asyncio
async def test_a_sealed_row_whose_payload_matches_is_verified():
    row = _row(
        params_hash=canonical_hash(PARAMS),
        result_hash=canonical_hash(HYDRATED_RESULT),
    )
    resp = await get_shared_report(token=row.token, db=_FakeDb(row, run_result_hash=None))

    assert resp.provenance.tamper_detected is False
    assert resp.provenance.status == "verified"
    assert resp.provenance.payload_verified is True
