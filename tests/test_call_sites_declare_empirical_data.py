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


def test_the_route_derives_empirical_from_the_parsed_upload(monkeypatch):
    """POST /telemetry/analyse parsed a file, so it says so - and no request field is involved."""
    import asyncio
    from types import SimpleNamespace

    from suspensionlab.backend.api.routes import telemetry_routes

    seen: list[dict] = []

    async def fake_bounded_run(fn, *args):
        seen.append({"args": args})
        raise RuntimeError("stop after the call")

    monkeypatch.setattr(telemetry_routes, "bounded_run", fake_bounded_run)
    monkeypatch.setattr(telemetry_routes, "_validate_telemetry_csv_schema", lambda _c: None)

    async def _read(*_a):
        return _bytes(_csv())

    upload = SimpleNamespace(content_type="text/csv", filename="session.csv", read=_read)
    db = SimpleNamespace(commit=_noop, refresh=_noop)

    # The route wraps a pipeline failure in an HTTPException; what matters is the call it made.
    with pytest.raises(Exception):
        asyncio.run(
            telemetry_routes.analyse_telemetry(
                file=upload, model_params=None, session_name=None,
                user=SimpleNamespace(user_id="u", team_id=None), db=db, gate=None,
            )
        )
    assert seen, "the route never reached the analysis"
    assert seen[-1]["args"][-1] is True, (
        "the route parsed an uploaded file and did not derive the empirical fact from it"
    )


def test_a_request_claiming_empirical_over_generated_data_still_reports_model_supported(monkeypatch):
    """The hole: a client asserting empirical cannot promote data the server did not observe."""
    from suspensionlab.physics.ai_engineering_authority import AIEngineeringToolRegistry

    seen: list[dict] = []

    def spy(csv_content, model_params=None, is_empirical_telemetry=False):
        seen.append({"empirical": is_empirical_telemetry, "csv": csv_content})
        raise RuntimeError("stop after the call")

    monkeypatch.setattr(ta, "analyse_session", spy)

    # The tool fabricated the CSV and the request claims it is empirical.
    with pytest.raises(RuntimeError):
        AIEngineeringToolRegistry.analyze_telemetry(
            csv_content=None, is_empirical_telemetry=True, user_context=None
        )
    assert seen[-1]["empirical"] is False, (
        "a request promoted data the server generated itself"
    )

    # Even a supplied CSV cannot be promoted by the request: the tool observed no upload.
    with pytest.raises(RuntimeError):
        AIEngineeringToolRegistry.analyze_telemetry(
            csv_content=_csv(), is_empirical_telemetry=True, user_context=None
        )
    assert seen[-1]["empirical"] is False


async def _noop(*_a, **_k):
    return None


def _bytes(text: str) -> bytes:
    return text.encode("utf-8")
