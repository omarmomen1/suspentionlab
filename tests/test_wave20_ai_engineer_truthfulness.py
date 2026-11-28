"""
tests/test_wave20_ai_engineer_truthfulness.py
=============================================
Wave 20 - AI engineer: nothing scripted may wear a measured badge.

Pins:
1. A scripted handler's answer comes back as an EXAMPLE with no evidence badges.
2. query_telemetry marks its synthetic trace as such and never as MEASURED.
3. The badge builder maps synthetic sources to EXAMPLE at 0.0 weight.
4. Without an LLM the response says it is a keyword classification.
"""

import os

from suspensionlab.backend.api.routes.ai_engineer_routes import (
    ILLUSTRATIVE_PREFIX,
    RULES_ONLY_NOTE,
    _as_illustrative_example,
    _build_badges_for_tools,
    _label_rules_only,
)
from suspensionlab.physics.ai_engineering_authority import AIEngineeringToolRegistry

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ROUTES = os.path.join(REPO, "src", "suspensionlab", "backend", "api", "routes", "ai_engineer_routes.py")
PAGE = os.path.join(REPO, "frontend", "app", "ai-engineer", "page.tsx")


class _FakeResponse:
    def __init__(self):
        self.diagnosis = "Front tire saturation in Turn 7 is driven by load transfer."
        self.answer = "Peak slip 7.2 deg, 1.42 g, 4850 N, R 0.94."
        self.structured_response = "### ANSWER\nFixed prose."
        self.engineering_interpretation = "Because."
        self.epistemic_classification = "MEASURED"
        self.epistemic_badges = [{"epistemic_status": "MEASURED", "evidence_weight": 0.95}]
        self.workflow = "turn7_tire_saturation"


def test_turn7_prompt_returns_example_badge_not_measured():
    """The scripted handlers answer as labeled examples, with no evidence badges."""
    labeled = _as_illustrative_example(_FakeResponse())
    assert labeled.epistemic_classification == "EXAMPLE"
    assert labeled.epistemic_badges == []
    assert labeled.answer.startswith(ILLUSTRATIVE_PREFIX)
    assert labeled.structured_response.startswith(ILLUSTRATIVE_PREFIX)
    assert labeled.workflow == "turn7_tire_saturation"  # routing untouched

    # the dispatch really applies it to all six scripted handlers
    routes = open(ROUTES, encoding="utf-8").read()
    assert routes.count("_as_illustrative_example(") == 7  # definition + six call sites
    for handler in (
        "_handle_understeer_and_ride_height",
        "_handle_turn7_tire_saturation",
        "_handle_lap_time_worse",
        "_handle_reduce_rear_roll",
        "_handle_model_correlation_poor",
        "_handle_setup_diff",
    ):
        assert f"await {handler}(" in routes


def test_query_telemetry_marks_synthetic():
    """No real session: the tool envelope says SYNTHETIC_EXAMPLE, not MEASURED."""
    env = AIEngineeringToolRegistry.query_telemetry(corner="Turn 7", user_context=None)
    assert env["source"] == "SYNTHETIC_EXAMPLE"
    data = env.get("data") or {}
    assert data.get("synthetic") is True
    assert "nothing here is measured" in (data.get("source_note") or "").lower()
    corner = data.get("corner_analysis") or {}
    assert corner.get("epistemic") == "EXAMPLE"
    assert (corner.get("observation") or "").startswith("Illustrative example - not your data.")


def test_badge_builder_never_measures_synthetic():
    """A synthetic source can never come out as MEASURED, whatever its id says."""
    badges = _build_badges_for_tools([
        {"source": "SYNTHETIC_EXAMPLE", "object_id": "turn7_measured", "model_version": "v1"},
        {"source": "MEASURED", "object_id": "real_run", "model_version": "v1"},
    ])
    assert badges[0]["epistemic_status"] == "EXAMPLE"
    assert badges[0]["evidence_weight"] == 0.0
    assert badges[1]["epistemic_status"] == "MEASURED"
    assert badges[1]["evidence_weight"] == 0.95


def test_no_gemini_responses_are_labeled(monkeypatch):
    """Without an API key, the response says it is a keyword classification."""
    import suspensionlab.backend.api.routes.ai_engineer_routes as mod

    monkeypatch.setattr(mod, "GEMINI_API_KEY", None)
    labeled = _label_rules_only(_FakeResponse())
    assert labeled.diagnosis.startswith(RULES_ONLY_NOTE)

    # with a key configured, nothing is added
    monkeypatch.setattr(mod, "GEMINI_API_KEY", "test-key")
    untouched = _label_rules_only(_FakeResponse())
    assert not untouched.diagnosis.startswith(RULES_ONLY_NOTE)

    page = open(PAGE, encoding="utf-8").read()
    assert "Scripted example answers - labeled EXAMPLE, not your data" in page
    assert "Real deterministic evidence" not in page
