"""The contract a client can key on: submit, keep the run id, poll, pay once.

``POST /api/v1/sensitivity`` used to hold one request open for thirteen quarter-car
solves. When anything in front of the API cut that request (the studio's rewrite hop
answers 500 text/plain at 30 s), the solver finished, the client was handed an error,
the answer was discarded, and the trial run had already been spent.

The route now answers 202 with a run id, and the client polls
``GET /api/v1/sensitivity/runs/{run_id}``. The tests below pin the three things a client
depends on:

* the submit names the run, in the body and in the ``X-Run-Id`` header;
* presenting that id again joins the same run, so the retry after a dropped connection
  neither opens nor pays for a second one;
* the answer is billed by the poll that returns it, once, and nothing at all is billed
  for a run that did not produce one.

The handlers are driven directly, the same way test_trial_charge_per_action.py drives the
handling routes. Only ``start`` (which would launch a background solve) and the trial
counter write are stood in for.
"""
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import select

import suspensionlab.backend.api.routes.sensitivity as sensitivity_route
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.services import tornado_runs
from suspensionlab.backend.services.trial_service import TrialService
from suspensionlab.shared.models import QuarterCarParamsSchema, RoadProfileSchema


def _payload(**overrides) -> sensitivity_route.TornadoRequest:
    return sensitivity_route.TornadoRequest(
        params=QuarterCarParamsSchema(), profile=RoadProfileSchema(), **overrides
    )


async def _make_user(db, *, trial: bool = True) -> SimpleNamespace:
    from suspensionlab.backend.database.models.user import User

    uid = uuid.uuid4()
    db.add(
        User(
            id=uid,
            email=f"{uid}@example.test",
            password_hash="not-a-real-hash",
            plan="TRIAL" if trial else "PRO",
        )
    )
    await db.commit()
    return SimpleNamespace(
        user_id=str(uid), plan="TRIAL" if trial else "PRO", team_id=None, is_trial=trial
    )


@pytest.fixture(autouse=True)
def started(monkeypatch):
    launched: list[str] = []

    def fake_start(job_id, request_data, solver):
        launched.append(str(job_id))

    monkeypatch.setattr(tornado_runs, "start", fake_start, raising=True)
    return launched


@pytest.fixture
def charges(monkeypatch):
    seen = {"assert": 0, "record": 0}

    async def fake_assert(db, user, action="simulate", delta=1):
        seen["assert"] += 1

    async def fake_record(db, user, action="simulate", delta=1):
        seen["record"] += 1

    monkeypatch.setattr(TrialService, "assert_trial_access", fake_assert, raising=True)
    monkeypatch.setattr(TrialService, "record_trial_usage", fake_record, raising=True)
    return seen


async def _submit(db, user, payload=None, run_id=None):
    response = Response()
    body = await sensitivity_route.sensitivity_analysis(
        payload=payload or _payload(),
        response=response,
        x_run_id=run_id,
        user=user,
        db=db,
        _admission=None,
    )
    # A returned response carries its own headers; the injected one only receives the
    # headers a plain dict return would use (the inline path).
    headers = body.headers if hasattr(body, "headers") else response.headers
    return body, headers.get("x-run-id")


def _accepted(body) -> dict:
    assert isinstance(body, sensitivity_route.JSONResponse), "a submit answers JSON, not the chart"
    assert body.status_code == 202
    return json.loads(body.body)


async def _finish(db, run_id) -> None:
    job = await db.get(JobRecord, uuid.UUID(run_id))
    job.status = "COMPLETED"
    job.result = {"base_kpis": {"rms_susp_travel": 1.0}, "sensitivities": []}
    db.add(job)
    await db.commit()


# ------------------------------------------------------------------- submit and join


async def test_the_submit_answers_202_with_a_run_id_the_client_keeps(db_session, started, charges):
    user = await _make_user(db_session)

    body, header_run_id = await _submit(db_session, user)
    accepted = _accepted(body)

    assert accepted["run_id"], "the client is given something to key on"
    assert accepted["poll"] == f"/api/v1/sensitivity/runs/{accepted['run_id']}"
    assert accepted["status"] == "queued"
    assert header_run_id == accepted["run_id"], "and the same id in the header the API already uses"
    assert started == [accepted["run_id"]]
    assert charges["record"] == 0, "starting a sweep bills nothing"


async def test_a_retry_presenting_the_same_id_joins_the_run(db_session, started, charges):
    user = await _make_user(db_session)
    first = _accepted((await _submit(db_session, user))[0])

    second = _accepted((await _submit(db_session, user, run_id=first["run_id"]))[0])

    assert second["run_id"] == first["run_id"]
    rows = (
        await db_session.execute(
            select(JobRecord).where(JobRecord.user_id == uuid.UUID(str(user.user_id)))
        )
    ).scalars().all()
    assert len(rows) == 1, "one run, not two"
    assert charges["record"] == 0


async def test_a_second_sweep_is_refused_with_the_run_to_poll(db_session, started, charges):
    user = await _make_user(db_session)
    first = _accepted((await _submit(db_session, user))[0])

    with pytest.raises(HTTPException) as refused:
        await _submit(db_session, user)

    assert refused.value.status_code == 429
    assert refused.value.detail["run_id"] == first["run_id"]
    assert refused.value.detail["poll"].endswith(first["run_id"])


async def test_a_malformed_run_id_is_a_400_not_a_new_run(db_session, started, charges):
    user = await _make_user(db_session)

    with pytest.raises(HTTPException) as refused:
        await _submit(db_session, user, run_id="not-a-uuid")

    assert refused.value.status_code == 400


# ------------------------------------------------------------------- poll and pay once


async def test_the_poll_returns_the_chart_and_charges_one_run(db_session, started, charges):
    user = await _make_user(db_session)
    run_id = _accepted((await _submit(db_session, user))[0])["run_id"]
    await _finish(db_session, run_id)

    for _ in range(3):
        view = await sensitivity_route.get_tornado_run(run_id, user=user, db=db_session)
        assert view["status"] == "completed"
        assert view["payload"]["sensitivities"] == []

    assert charges["record"] == 1, "three polls, one answer, one trial run"


async def test_a_poll_while_it_solves_returns_no_answer_and_charges_nothing(
    db_session, started, charges
):
    user = await _make_user(db_session)
    run_id = _accepted((await _submit(db_session, user))[0])["run_id"]

    view = await sensitivity_route.get_tornado_run(run_id, user=user, db=db_session)

    assert view["status"] == "queued"
    assert "payload" not in view
    assert charges["record"] == 0


async def test_polling_a_run_another_account_opened_is_a_404(db_session, started, charges):
    owner = await _make_user(db_session)
    stranger = await _make_user(db_session)
    run_id = _accepted((await _submit(db_session, owner))[0])["run_id"]
    await _finish(db_session, run_id)

    with pytest.raises(HTTPException) as missing:
        await sensitivity_route.get_tornado_run(run_id, user=stranger, db=db_session)

    assert missing.value.status_code == 404
    assert charges["record"] == 0, "nothing is charged to the stranger either"


async def test_polling_an_unknown_id_is_a_404(db_session, started, charges):
    user = await _make_user(db_session)

    with pytest.raises(HTTPException) as missing:
        await sensitivity_route.get_tornado_run(str(uuid.uuid4()), user=user, db=db_session)

    assert missing.value.status_code == 404


# ------------------------------------------------- the inline path, kept for SDK callers


async def test_async_run_false_still_answers_with_the_chart_in_one_response(
    db_session, started, charges, monkeypatch
):
    """A caller that cannot poll keeps the old contract, and is billed once, on success."""
    user = await _make_user(db_session)
    chart = {"base_kpis": {"rms_susp_travel": 1.0}, "sensitivities": []}

    async def fake_solve(payload):
        return chart

    monkeypatch.setattr(sensitivity_route, "run_tornado_solve", fake_solve, raising=True)

    body, header_run_id = await _submit(db_session, user, payload=_payload(async_run=False))

    assert body == chart
    assert header_run_id, "the inline path names its run too"
    assert charges["record"] == 1
