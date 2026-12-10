"""The handling responses carry their assumptions twice: the sentences as before, and the objects a page renders.

`assumptions_warnings` is the list of sentences these routes have always returned, and something else
may read it, so it stays. `assumption_notices` is the same assumptions as objects with a stable code,
the sentence, the figure, its unit and the response fields it moves. Both come from one list in the
route, so a page cannot render a different set from the one the sentences describe.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_diagram_bounded import _FALLBACK_ROLL_CENTER_M

# The page's car, with no unsprung mass and no wheel rate: every notice fires.
BARE_CAR = {
    "m": 1320.0,
    "h_cg": 0.42,
    "tw_f": 1.62,
    "tw_r": 1.62,
    "K_arb_f": 20000.0,
    "K_arb_r": 10000.0,
    "C_l": 1.65,
    "C_d": 0.30,
    "frontal_area": 2.2,
}
FULL_CAR = {
    **BARE_CAR,
    "m_uf": 37.5,
    "m_ur": 37.5,
    "K_wheel_f": 45000.0,
    "K_wheel_r": 52000.0,
    "rc_f": 0.05,
    "rc_r": 0.06,
}
NOTICE_KEYS = {"code", "message", "assumed_value", "unit", "affects", "assumed_values"}


def _diagram(body: dict) -> dict:
    req = handling_routes.HandlingDiagramRequest(**body)
    return asyncio.run(
        handling_routes.get_handling_diagram(req=req, response=Response(), user=None, db=None)
    )


def _scenario(body: dict) -> dict:
    req = handling_routes.HandlingScenarioRequest(**body)
    return asyncio.run(
        handling_routes.run_handling_scenario(req=req, response=Response(), user=None, db=None)
    )


def test_the_diagram_payload_carries_the_notices_as_objects():
    out = _diagram({"params": dict(BARE_CAR)})

    notices = out["assumption_notices"]
    assert isinstance(notices, list) and notices
    for notice in notices:
        assert set(notice) == NOTICE_KEYS
        assert isinstance(notice["code"], str) and notice["code"].isupper()
        assert isinstance(notice["message"], str) and notice["message"]
        assert isinstance(notice["assumed_value"], float)
        assert isinstance(notice["unit"], str) and notice["unit"]
        assert isinstance(notice["affects"], list)
        assert all(isinstance(field, str) for field in notice["affects"])


def test_the_two_fields_are_the_same_assumptions_in_the_same_order():
    out = _diagram({"params": dict(BARE_CAR)})

    assert [n["message"] for n in out["assumption_notices"]] == out["assumptions_warnings"]


def test_the_wheel_rate_notice_carries_the_figure_unit_and_what_it_moves():
    out = _diagram({"params": dict(BARE_CAR)})
    front = next(
        n for n in out["assumption_notices"]
        if n["code"] == "WHEEL_RATE_ASSUMED" and "K_wheel_f" in n["message"]
    )

    assert front["assumed_value"] == pytest.approx(
        handling_routes.WHEEL_RATE_DEFAULTS_N_PER_M["K_wheel_f"]
    )
    assert front["unit"] == "N/m"
    assert front["affects"] == ["kus_linear_deg_per_g", "load_transfer_summary", "points"]


def test_the_unsprung_notice_carries_the_figure_and_the_axle_basis():
    out = _diagram({"params": dict(BARE_CAR)})
    front = next(
        n for n in out["assumption_notices"]
        if n["code"] == "UNSPRUNG_MASS_ASSUMED" and "m_uf" in n["message"]
    )

    assert front["assumed_value"] == pytest.approx(handling_routes.UNSPRUNG_DEFAULT_KG_PER_AXLE)
    assert front["unit"] == "kg"
    assert "kus_linear_deg_per_g" in front["affects"]


def test_the_roll_center_notice_carries_both_heights():
    out = _diagram({"params": dict(BARE_CAR)})
    notice = next(n for n in out["assumption_notices"] if n["code"] == "ROLL_CENTER_DEFAULTED")

    assert notice["unit"] == "m"
    assert notice["assumed_values"] == {
        "front": pytest.approx(_FALLBACK_ROLL_CENTER_M["front"]),
        "rear": pytest.approx(_FALLBACK_ROLL_CENTER_M["rear"]),
    }
    assert notice["affects"] == ["roll_center_heights_m"]


def test_a_car_that_carries_everything_gets_no_notices_and_no_sentences():
    out = _diagram({"params": dict(FULL_CAR)})

    assert out["assumption_notices"] == []
    assert out["assumptions_warnings"] == []


def test_the_scenario_payload_carries_the_notices_as_objects_too():
    out = _scenario({"params": dict(BARE_CAR)})

    notices = out["assumption_notices"]
    assert [n["message"] for n in notices] == out["assumptions_warnings"]
    wheel = next(n for n in notices if n["code"] == "WHEEL_RATE_ASSUMED")
    assert wheel["affects"] == ["metrics", "time_series", "validity"]


def test_the_affects_lists_name_fields_the_response_actually_has():
    diagram = _diagram({"params": dict(BARE_CAR)})
    for notice in diagram["assumption_notices"]:
        for field in notice["affects"]:
            assert field in diagram["diagram"], field

    scenario = _scenario({"params": dict(BARE_CAR)})
    for notice in scenario["assumption_notices"]:
        for field in notice["affects"]:
            assert field in scenario, field


def test_the_notice_schema_is_published_in_the_openapi_document():
    """A client generated from the schema must be able to see assumption_notices and its shape.

    Reading the pydantic class proves nothing about the document a client is generated from: both
    synchronous handling routes published an empty 200 schema, so the field existed only in their
    prose and a generated client could not see it. This reads the published document instead.
    """
    from fastapi.testclient import TestClient

    from suspensionlab.backend.api.main import app

    response = TestClient(app).get("/openapi.json")
    assert response.status_code == 200
    doc = response.json()
    components = doc["components"]["schemas"]

    for path in ("/api/v1/handling/diagram", "/api/v1/handling/scenario"):
        schema = doc["paths"][path]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
        assert "$ref" in schema, f"{path} publishes no body schema for its 200 response"
        model = components[schema["$ref"].rsplit("/", 1)[-1]]
        properties = model["properties"]
        assert "assumption_notices" in properties, f"{path} does not declare assumption_notices"
        assert properties["assumption_notices"]["type"] == "array"
        items = properties["assumption_notices"]["items"]
        assert items["$ref"].rsplit("/", 1)[-1] == "AssumptionNotice"

    notice = components["AssumptionNotice"]["properties"]
    assert {"code", "message", "assumed_value", "unit", "affects"} <= set(notice)
    assert all(notice[name].get("description") for name in ("code", "message", "assumed_value", "unit", "affects"))
