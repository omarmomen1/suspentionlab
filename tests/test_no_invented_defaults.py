"""A record the user created must not be stamped with invented names or evidence."""
import uuid
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from suspensionlab.backend.database.core import Base
from suspensionlab.backend.database import models  # noqa: F401
from suspensionlab.backend.services.engineering_question_service import EngineeringQuestionService
from suspensionlab.backend.services.timeline_decision_service import TimelineDecisionService

INVENTED = ("Formula 1 2026 Spec", "Spa-Francorchamps", "Lead Dynamics Engineer", "CAR-2026-07", "SETUP-PROD", "SETUP-BASE", "sess-live")


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_question_without_vehicle_or_setup_stores_null(db):
    q = await EngineeringQuestionService.create_question(
        db=db, user_id=str(uuid.uuid4()), user_name="Omar",
        title="Rear damper rebound", question_text="Rebound looks high on a damper at corner entry",
    )
    assert q["vehicle_id"] is None
    assert q["setup_id"] is None
    assert q["linked_evidence"] == []
    assert q["linked_telemetry_ids"] == []
    assert not any(t in str(q) for t in INVENTED)


@pytest.mark.asyncio
async def test_timeline_event_without_refs_or_author_stores_null(db):
    ev = await TimelineDecisionService.create_timeline_event(
        db=db, user_id=str(uuid.uuid4()), team_id=None,
        event_type="simulation", title="Ran a sim", description="Ran a simulation",
    )
    assert ev["author"] is None
    assert ev["vehicle_ref"] is None
    assert ev["setup_ref"] is None
    assert ev["model_version"] is None
    assert not any(t in str(ev) for t in INVENTED)


@pytest.mark.asyncio
async def test_search_returns_no_invented_sessions_or_vehicles(db):
    from suspensionlab.backend.services.universal_search_service import UniversalSearchService
    uid = str(uuid.uuid4())
    for q in ("silverstone", "spa", "fp2", "amr24", "mcl38", "gt3", "session"):
        res = await UniversalSearchService.search(db=db, query=q, user_id=uid)
        cats = {r["category"] for r in res["results"]}
        assert "telemetry" not in cats, q
        assert "vehicles" not in cats, q


def test_ai_engineer_object_ids_skip_missing():
    from suspensionlab.backend.api.routes.ai_engineer_routes import _object_ids
    assert _object_ids({"object_id": "A"}, {"object_id": None}, {}) == ["A"]
    assert _object_ids({}, {}) == []


@pytest.mark.asyncio
async def test_scoring_does_not_write_fleet_rows_or_claim_a_percentile(db):
    from sqlalchemy import select, func
    from suspensionlab.backend.api.routes.score_routes import submit_score, SubmitScoreRequest
    from suspensionlab.backend.database.models.setup_score import SetupScore
    req = SubmitScoreRequest(vehicle_class="road", rms_body_accel_ms2=0.6, rms_tire_load_var_n=300.0, peak_susp_travel_mm=40.0)
    for _ in range(3):
        out = await submit_score(req, user=None, db=db)
        assert out["submitted"] is False
        assert out["percentile"] is None and out["fleet_size"] is None
        assert isinstance(out["score"], (int, float))
    n = (await db.execute(select(func.count()).select_from(SetupScore))).scalar_one()
    assert n == 0


@pytest.mark.asyncio
async def test_score_reports_assumed_inputs_and_uses_supplied_ones(db):
    from suspensionlab.backend.api.routes.score_routes import submit_score, SubmitScoreRequest
    base = dict(vehicle_class="road", rms_body_accel_ms2=0.6, rms_tire_load_var_n=300.0, peak_susp_travel_mm=40.0)
    none_given = await submit_score(SubmitScoreRequest(**base), user=None, db=db)
    assert {a["name"] for a in none_given["assumptions"]} == {"static tire load", "travel window"}
    given = await submit_score(SubmitScoreRequest(**base, static_load_per_corner_n=4200.0, travel_window_mm=80.0), user=None, db=db)
    assert given["assumptions"] == []
    assert given["inputs"]["static_load_per_corner_n"] == 4200.0


@pytest.mark.asyncio
async def test_trial_decision_demo_writes_no_decision_row(db, monkeypatch):
    from sqlalchemy import select, func
    from suspensionlab.backend.services.trial_service import TrialService
    from suspensionlab.backend.database.models.engineering_decision import EngineeringDecision

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(TrialService, "assert_trial_access", staticmethod(_allow))  # access is not what this test is about
    out = await TrialService.create_trial_decision(db, object(), {"question": "q", "selected_option": {"params": {"k_s": 1.0}}})
    assert out["persisted"] is False and out["decision_id"] is None
    n = (await db.execute(select(func.count()).select_from(EngineeringDecision))).scalar_one()
    assert n == 0
