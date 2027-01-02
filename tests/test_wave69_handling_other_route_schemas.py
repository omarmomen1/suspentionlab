"""The published document has to describe what these three routes return.

At base 58e7c116 /openapi.json published {"application/json": {"schema": {}}} for
/api/v1/handling/compare, /sweep and /investigate: an empty schema. A generated client had nothing
to bind against, and a reader of the published document learned nothing about the payload the
handler returns, while the handler returned 61148, 347 and 228 bytes of JSON respectively.

The property lists below are the keys those handlers actually return, measured by calling each
handler with a stubbed trial and question service so the payload is deterministic. The document now
declares them, with additionalProperties true because each model is declared extra="allow" so a key
added later can never be dropped from the response.
"""
from __future__ import annotations

import pytest

ROUTES = {
    "/api/v1/handling/compare": {
        "component": "HandlingComparisonResponse",
        "properties": {
            "confidence",
            "diagram_a",
            "diagram_b",
            "limitations",
            "metrics_summary",
            "setup_a_name",
            "setup_b_name",
            "speed_kph",
            "what_changed",
            "what_got_worse",
            "what_improved",
            "why",
        },
    },
    "/api/v1/handling/sweep": {
        "component": "HandlingSweepResponse",
        "properties": {"parameter_name", "speed_kph", "sweep_results"},
    },
    "/api/v1/handling/investigate": {
        "component": "HandlingInvestigationResponse",
        "properties": {"question_id", "title", "status", "message"},
    },
}


async def _document(client) -> dict:
    response = await client.get("/openapi.json")
    assert response.status_code == 200, response.text
    return response.json()


def _published_schema(document: dict, path: str) -> dict:
    node = document["paths"][path]["post"]["responses"]["200"]
    return node["content"]["application/json"]["schema"]


class TestThePublishedDocumentDescribesTheseResponses:
    @pytest.mark.parametrize("path", sorted(ROUTES))
    async def test_the_schema_is_not_empty(self, client, path):
        document = await _document(client)
        schema = _published_schema(document, path)

        assert schema, (
            f"{path} publishes an empty response schema, so the document says nothing about the "
            f"payload it returns: {schema!r}"
        )
        assert "$ref" in schema, f"{path} publishes an inline schema with no named component: {schema!r}"

    @pytest.mark.parametrize("path", sorted(ROUTES))
    async def test_the_component_carries_every_key_the_handler_returns(self, client, path):
        document = await _document(client)
        expected = ROUTES[path]
        schema = _published_schema(document, path)
        name = schema["$ref"].rsplit("/", 1)[-1]

        assert name == expected["component"], f"{path} points at {name}"
        component = document["components"]["schemas"][name]
        assert set(component["properties"]) == expected["properties"]
        assert set(component.get("required", [])) == expected["properties"]
        # extra="allow": the model must never drop a key the handler adds later
        assert component.get("additionalProperties") is True, (
            f"{name} forbids unknown properties, so a key the handler adds would be dropped from "
            f"the response: {component.get('additionalProperties')!r}"
        )
