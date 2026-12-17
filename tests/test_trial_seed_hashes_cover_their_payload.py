"""A seeded trial's run must carry the hash of the payload beside each column.

The trial seed stamped one combined reproducibility hash into both columns, truncated into
params_hash (params_hash=repro_hash[:16], result_hash=repro_hash). Every report minted from such a
run was unverifiable by construction: the reader hashes the stored payload and compares it to the
column, and a truncated hash of something else cannot match. The demo report a prospect opens was
accused of tampering for exactly this reason.

These tests pin the seed's behaviour at the seam that builds the columns, and then prove the
property that matters: a report minted from a seeded run verifies.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from suspensionlab.backend.api.routes.share_routes import get_shared_report
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.backend.services import report_service
from suspensionlab.backend.services.trial_service import seeded_run_hashes

USER_ID = str(uuid.uuid4())
PARAMS = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}
KPIS = {"rms_body_accel": 0.421, "rms_susp_travel": 0.018, "peak_susp_travel": 0.052}


def test_each_seeded_column_is_the_hash_of_its_own_payload():
    hashes = seeded_run_hashes(PARAMS, KPIS)

    assert hashes["params_hash"] == canonical_hash(PARAMS)
    assert hashes["result_hash"] == canonical_hash(KPIS)
    # The defect was a truncation: the params column held the first 16 characters of a combined
    # hash. Nothing in the seed may hand back a short value.
    assert len(hashes["params_hash"]) == 64
    assert len(hashes["result_hash"]) == 64
    assert hashes["params_hash"] != hashes["result_hash"]


def _seeded_run() -> SimulationRun:
    return SimulationRun(
        id=uuid.uuid4(),
        label="RUN-000501",
        seq=501,
        user_id=uuid.UUID(USER_ID),
        title="FS EV Baseline Corner Entry Simulation",
        simulation_type="quarter_car",
        vehicle_ref="SLP-FS-EV-01",
        setup_ref="Setup A — Baseline",
        track_ref="FS-Michigan-Autocross",
        params=dict(PARAMS),
        result=dict(KPIS),
        physics_version="qc-v2",
        solver_version="rk4",
        model_validity={"status": "UNVALIDATED"},
        created_at=datetime.now(timezone.utc),
        **seeded_run_hashes(PARAMS, KPIS),
    )


def _db_returning(*results):
    db = AsyncMock()
    responses = []
    for value in results:
        holder = MagicMock()
        holder.scalar_one_or_none.return_value = value
        responses.append(holder)
    while len(responses) < 6:
        holder = MagicMock()
        holder.scalar_one_or_none.return_value = None
        responses.append(holder)
    db.execute = AsyncMock(side_effect=responses)
    return db


def _db_serving(report):
    db = AsyncMock()
    holder = MagicMock()
    holder.scalar_one_or_none.return_value = report
    db.execute = AsyncMock(return_value=holder)
    return db


@pytest.mark.asyncio
async def test_a_report_minted_from_a_seeded_run_is_not_accused_of_tampering():
    report = await report_service.create_or_get_persisted_report(
        _db_returning(_seeded_run()), "RUN-000501", USER_ID, "demo@trial.example", "LEAD_ENGINEER"
    )
    report.is_public = True
    report.created_at = datetime.now(timezone.utc)

    resp = await get_shared_report(token=report.token, db=_db_serving(report))

    assert resp.provenance.tamper_detected is False
    assert resp.provenance.payload_verified is True
