"""An unhandled failure in the verdict route must not come back as a 4xx that blames the caller.

Measured on master 60c46fc4: a legal QuarterCarKPIs body for an overdamped run (the solver returns
zeta_s = None at c = 8,818 N s/m, 1.894x the 4,655.64 N s/m critical value) crashed inside
decision_engine._calculate_confidence, and the route answered HTTP 400 "The request could not be
processed. Check the submitted parameters and try again." The body was legal; the fault was ours.

These tests pin the error path only. What an overdamped verdict should report, and the None that
decision_engine.py compares to 0.25, are left alone: that file is hash-frozen and the choice under
it is a product decision, not a bug fix.
"""
from __future__ import annotations

VERDICT_PATH = "/api/v1/analyze/verdict"

# Phrasings that put our crash on the caller. None may appear in a 5xx detail.
BLAME_PHRASES = (
    "submitted parameters",
    "check the",
    "could not be processed",
    "invalid",
)

# The detail may not guess at a cause either: the overdamped case is the one that
# crashes today, and naming damping would be the guess this route cannot support.
CAUSE_WORDS = ("damping", "zeta", "overdamped", "underdamped")


def _kpis_at(c: float) -> dict:
    """A real solver run at this damper, shaped as the route's QuarterCarKPIs."""
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

    result = run_quarter_car_analysis(
        QuarterCarParams(m_s=300.0, m_u=35.0, k_s=25000.0, c=c, k_t=200000.0),
        RoadProfile(profile_type="bump", amplitude=0.05, duration=2.0),
    )
    return {
        "f_n_s": result.f_n_s,
        "f_n_u": result.f_n_u,
        "zeta_s": result.zeta_s,
        "rms_body_accel": result.rms_body_accel,
        "peak_susp_travel": result.peak_susp_travel,
        "peak_transmissibility": result.peak_transmissibility,
        "freq_at_peak_tx": result.freq_at_peak_tx,
    }


def _body(c: float) -> dict:
    return {
        "kpis": _kpis_at(c),
        "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": c, "success": True},
        "params": {"m_s": 300.0, "m_u": 35.0, "k_s": 25000.0, "c": c, "k_t": 200000.0},
    }


def _assert_honest_5xx(response) -> dict:
    assert response.status_code >= 500, (
        "a legal body crashed the route and the caller was told it was their fault: "
        f"HTTP {response.status_code} {response.text}"
    )
    payload = response.json()
    detail = str(payload.get("detail", "")).lower()
    for phrase in BLAME_PHRASES:
        assert phrase not in detail, f"the 5xx still blames the caller with {phrase!r}: {detail!r}"
    for word in CAUSE_WORDS:
        assert word not in detail, f"the 5xx names a cause it has not established ({word!r}): {detail!r}"
    assert "request_id" in payload, "the 5xx dropped the request id the envelope exists to carry"
    return payload


class TestAnOverdampedSetupIsRefusedRatherThanBlamed:
    """The 5xx this class used to pin is now a 422 refusal that names overdamping.

    A 5xx was honest about whose fault the crash was, but it was still not an answer: the setup
    stayed unscoreable and the driver learned nothing. The refusal says which case it is.
    """

    async def test_the_overdamped_body_is_refused_not_scored(self, authenticated_client):
        body = _body(8818.0)
        assert body["kpis"]["zeta_s"] is None, "the solver's own value for this damper is None"

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 422, response.text
        payload = response.json()
        assert "overdamped" in str(payload["detail"]).lower()
        assert "score" not in payload

    async def test_the_refusal_blames_neither_the_caller_nor_a_crash(self, authenticated_client):
        response = await authenticated_client.post(VERDICT_PATH, json=_body(8818.0))

        detail = str(response.json()["detail"]).lower()
        assert "check the submitted parameters" not in detail
        assert "our service" not in detail and "our side" not in detail


class TestTheOrdinaryCaseIsUntouched:
    async def test_a_damped_setup_still_gets_its_verdict(self, authenticated_client):
        response = await authenticated_client.post(VERDICT_PATH, json=_body(2050.0))

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["status"] == "CONFLICT"
        assert "VIRTUAL VS. PHYSICAL LIMITS" in payload["headline"]
        assert payload["score"] == 65
        assert payload["score_label"] == "Solver/Reality Disagreement"


class TestABadBodyIsStillRefusedAsTheCallersOwn:
    """A route that turns everything into a 500 would be a different lie."""

    async def test_a_missing_field_is_a_422(self, authenticated_client):
        body = _body(2050.0)
        del body["kpis"]["f_n_s"]

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 422, response.text

    async def test_an_impossible_mass_ratio_is_a_422(self, authenticated_client):
        body = _body(2050.0)
        body["params"]["m_u"] = 400.0  # heavier than the sprung mass

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 422, response.text


class TestTheErrorPathItself:
    async def test_an_unexpected_exception_is_a_5xx(self, authenticated_client, monkeypatch):
        def boom(*args, **kwargs):
            raise RuntimeError("synthetic failure inside the verdict computation")

        monkeypatch.setattr(
            "suspensionlab.backend.api.routes.analytics.generate_setup_verdict", boom
        )

        response = await authenticated_client.post(VERDICT_PATH, json=_body(2050.0))

        _assert_honest_5xx(response)

    async def test_a_refusal_raised_inside_the_block_keeps_its_own_status(
        self, authenticated_client, monkeypatch
    ):
        from fastapi import HTTPException

        def refuse(*args, **kwargs):
            raise HTTPException(status_code=409, detail="This setup is already being scored.")

        monkeypatch.setattr(
            "suspensionlab.backend.api.routes.analytics.generate_setup_verdict", refuse
        )

        response = await authenticated_client.post(VERDICT_PATH, json=_body(2050.0))

        assert response.status_code == 409, response.text
        assert response.json()["detail"] == "This setup is already being scored."
