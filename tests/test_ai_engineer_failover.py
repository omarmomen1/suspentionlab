"""
tests/test_ai_engineer_failover.py
==================================
Unit tests for AI Engineer multi-provider zero-downtime failover:
1. Gemini HTTP 429 rate limit fails over to Groq (returns Groq answer and model name).
2. Gemini HTTP 429 + Groq 500 double failure falls over cleanly to rules-only mode without raising.
3. Gemini 4 models do not override temperature in generationConfig.
"""
import json
import pytest
import httpx
from unittest.mock import patch, AsyncMock

from suspensionlab.backend.api.routes.ai_engineer_routes import (
    _call_llm_with_failover,
    RULES_ONLY_NOTE,
)


@pytest.mark.asyncio
async def test_gemini_429_fails_over_to_groq(monkeypatch):
    """When Gemini returns HTTP 429, the failover chain calls Groq and succeeds."""
    import suspensionlab.backend.api.routes.ai_engineer_routes as mod

    monkeypatch.setattr(mod, "GEMINI_API_KEY", "mock-gemini-key")
    monkeypatch.setattr(mod, "GROQ_API_KEY", "mock-groq-key")

    groq_json_reply = {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "diagnosis": "Groq analyzed tire saturation in Turn 7.",
                        "root_cause": "Lateral load transfer exceeds front axle capacity.",
                        "setup_summary": "Stiffen rear anti-roll bar by 15%."
                    })
                }
            }
        ]
    }

    async def mock_post(self, url, *args, **kwargs):
        if "generativelanguage.googleapis.com" in str(url):
            # Simulate Gemini 429 Rate Limit
            return httpx.Response(status_code=429, json={"error": {"message": "Resource exhausted"}})
        elif "api.groq.com" in str(url):
            # Assert authorization header contains Bearer mock-groq-key
            headers = kwargs.get("headers", {})
            assert headers.get("Authorization") == "Bearer mock-groq-key"
            return httpx.Response(status_code=200, json=groq_json_reply)
        return httpx.Response(status_code=404)

    with patch.object(httpx.AsyncClient, "post", new=mock_post):
        text, model_name = await _call_llm_with_failover("Explain front tire saturation", max_tokens=4096)
        assert "Groq analyzed" in text
        assert model_name in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")


@pytest.mark.asyncio
async def test_gemini_and_groq_double_failure_falls_over_to_rules_only(monkeypatch):
    """When both Gemini and Groq fail (429, 500, timeout), fallback returns deterministic rules-only without raising."""
    import suspensionlab.backend.api.routes.ai_engineer_routes as mod

    monkeypatch.setattr(mod, "GEMINI_API_KEY", "mock-gemini-key")
    monkeypatch.setattr(mod, "GROQ_API_KEY", "mock-groq-key")

    async def mock_post(self, url, *args, **kwargs):
        if "generativelanguage.googleapis.com" in str(url):
            return httpx.Response(status_code=429, json={"error": "Rate limit"})
        elif "api.groq.com" in str(url):
            return httpx.Response(status_code=500, json={"error": "Internal Server Error"})
        return httpx.Response(status_code=500)

    with patch.object(httpx.AsyncClient, "post", new=mock_post):
        text, model_name = await _call_llm_with_failover("Car is bouncing over bumps", max_tokens=4096)
        assert model_name == "rules-only"
        data = json.loads(text)
        assert "diagnosis" in data or "problem_summary" in data


@pytest.mark.asyncio
async def test_gemini_4_generation_config_no_temperature_override(monkeypatch):
    """Gemini-4 models leave temperature at default and use 4096 maxOutputTokens."""
    import suspensionlab.backend.api.routes.ai_engineer_routes as mod

    monkeypatch.setattr(mod, "GEMINI_API_KEY", "mock-gemini-key")
    monkeypatch.setattr(mod, "GEMINI_MODEL_PRIMARY", "gemini-4-hydrogen")

    recorded_payload = {}

    async def mock_post(self, url, *args, **kwargs):
        nonlocal recorded_payload
        recorded_payload = kwargs.get("json", {})
        return httpx.Response(
            status_code=200,
            json={"candidates": [{"content": {"parts": [{"text": "Gemini 4 response"}]}}]}
        )

    with patch.object(httpx.AsyncClient, "post", new=mock_post):
        text, model_name = await _call_llm_with_failover("Test prompt", max_tokens=4096)
        assert text == "Gemini 4 response"
        assert model_name == "gemini-4-hydrogen"
        gen_cfg = recorded_payload.get("generationConfig", {})
        assert gen_cfg.get("maxOutputTokens") == 4096
        assert "temperature" not in gen_cfg  # temperature override not forced on gemini-4-*
