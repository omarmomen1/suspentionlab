"""The call sites that know say so; the ones that fabricate the data say nothing.

A conservative default is not the same as a correct call site. residual_analysis now requires
evidence before it labels a channel EMPIRICALLY_VALIDATED, which is right - but two callers pass
data they did not invent, and leaving them silent would under-claim for a customer who uploaded a
real measurement.

So each caller states what it knows, and it comes from the request or from the artifact rather than
from a hardcoded True:
  * the AI tools accept is_empirical_telemetry from the request and pass it through;
  * when a tool fabricates the telemetry itself, the answer is False whatever the request said.

These tests spy on the call rather than assert the label, because the label is already covered by
test_residual_label_needs_empirical_evidence.py and what is in question here is what each call site
declares.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics import telemetry_analysis as ta


@pytest.fixture
def residual_calls(monkeypatch):
    """Record the kwargs every compute_residuals call receives, and run the real function."""
    seen: list[dict] = []
    real = ta.compute_residuals

    def spy(*args, **kwargs):
        seen.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(ta, "compute_residuals", spy)
    return seen


def _csv() -> str:
    """A short measured-shaped session: speed, lateral and vertical acceleration."""
    t = np.linspace(0.0, 10.0, 400)
    rows = ["time,speed,lat_g,vert_g"]
    for ti in t:
        rows.append(f"{ti:.3f},{28.5 + 2.0 * np.sin(ti):.3f},{1.1 * np.sin(2 * np.pi * 0.4 * ti):.4f},{0.9 * np.sin(2 * np.pi * 1.5 * ti):.4f}")
    return "\n".join(rows)


MODEL = {"m_s": 300.0, "m_u": 35.0, "k_s": 25000.0, "c": 2050.0, "k_t": 200000.0, "MR": 0.85}


def test_analyse_session_passes_the_declaration_through(residual_calls):
    ta.analyse_session(_csv(), model_params=dict(MODEL), is_empirical_telemetry=True)
    assert residual_calls, "analyse_session never reached compute_residuals, so nothing is proven"
    assert residual_calls[-1].get("is_empirical_telemetry") is True


def test_analyse_session_does_not_claim_empirical_by_default(residual_calls):
    ta.analyse_session(_csv(), model_params=dict(MODEL))
    assert residual_calls, "analyse_session never reached compute_residuals"
    assert residual_calls[-1].get("is_empirical_telemetry") is False


def test_analyze_telemetry_passes_the_request_flag(monkeypatch):
    from suspensionlab.physics.ai_engineering_authority import AIEngineeringToolRegistry

    seen: list[dict] = []

    def spy(csv_content, model_params=None, is_empirical_telemetry=False):
        seen.append({"empirical": is_empirical_telemetry, "csv": csv_content})
        raise RuntimeError("stop after the call")

    monkeypatch.setattr(ta, "analyse_session", spy)

    with pytest.raises(RuntimeError):
        AIEngineeringToolRegistry.analyze_telemetry(
            csv_content=_csv(), is_empirical_telemetry=True, user_context=None
        )
    assert seen[-1]["empirical"] is True


def test_analyze_telemetry_fabricated_data_is_never_empirical(monkeypatch):
    from suspensionlab.physics.ai_engineering_authority import AIEngineeringToolRegistry

    seen: list[dict] = []

    def spy(csv_content, model_params=None, is_empirical_telemetry=False):
        seen.append({"empirical": is_empirical_telemetry, "csv": csv_content})
        raise RuntimeError("stop after the call")

    monkeypatch.setattr(ta, "analyse_session", spy)

    with pytest.raises(RuntimeError):
        AIEngineeringToolRegistry.analyze_telemetry(
            csv_content=None, is_empirical_telemetry=True, user_context=None
        )
    assert seen[-1]["empirical"] is False, (
        "a fabricated dataset was declared measured because the request asked for it"
    )
