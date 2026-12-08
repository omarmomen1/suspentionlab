"""
tests/test_trial_seed_claims_only_computed_facts.py
===================================================
Every trial is seeded with a "Hero Experiment": +10% front roll stiffness. The
seeded record used to assert a -6.4% roll angle attenuation, a +7.8% front outer
tire load variation, a causal chain moving roll couple percentage 54.2% -> 56.8%,
a confidence of 0.96 and a recommendation. None of it came from the model.

The quarter-car path has no anti-roll stiffness term: `k_arb_f` 4500 -> 4950
returns identical KPIs while `k_s` +20% moves them, so the seeded comparison
produces no difference at all.

These tests hold the record to what was computed, and stop the invented numbers
coming back.
"""
from __future__ import annotations

import inspect
import uuid

import pytest
from sqlalchemy import select

from suspensionlab.backend.database.models.experiment import ExperimentRecord
from suspensionlab.backend.services import trial_service


def _body() -> dict:
    return {
        "email": f"seed-claims-{uuid.uuid4().hex[:10]}@apex-eval.com",
        "password": "SeedClaims123!45",
        "name": "Seed Claims Probe",
        "organization_name": "Seed Claims Motors",
    }


@pytest.mark.asyncio
async def test_the_seeded_experiment_claims_nothing_the_model_did_not_compute(client, db_session):
    response = await client.post("/api/v1/trials/register", json=_body())
    assert response.status_code in (200, 201), response.text

    rows = (
        await db_session.execute(
            select(ExperimentRecord).where(
                ExperimentRecord.author == "Evaluation Dynamics Engineer"
            )
        )
    ).scalars().all()

    assert rows, "the trial seed created no experiment record"
    for record in rows:
        assert record.improvements == [], f"an improvement nobody computed: {record.improvements}"
        assert record.regressions == [], f"a regression nobody computed: {record.regressions}"
        assert record.causal_chain == [], f"a causal chain nobody derived: {record.causal_chain}"
        assert record.confidence == 0.0, f"a confidence nobody measured: {record.confidence}"
        assert "no difference" in (record.recommendation or "").lower(), record.recommendation

        # The travel-envelope constraint is derived from the computed KPI, so it
        # can be checked against the KPI rather than trusted.
        detail = record.constraint_details[0]
        actual = round(float(record.baseline_metrics["peak_susp_travel_mm"]), 3)
        assert detail["actual"] == actual
        assert detail["passed"] == (actual <= detail["limit"])


def test_the_invented_claims_cannot_come_back():
    source = inspect.getsource(trial_service)
    for banned in (
        "Roll Angle Attenuation",
        "54.2% -> 56.8%",
        "margin_mm",
        "confidence=0.96",
        "Tire Load Variation (Front Outer)",
    ):
        assert banned not in source, (
            f"a claim the model does not compute is back in trial_service: {banned!r}"
        )
