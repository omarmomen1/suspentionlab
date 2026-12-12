"""An overdamped setup gets a verdict that says so, and no damping-ratio number.

decision_engine.py compared result.zeta_s against 0.25 without asking whether it was a number. For an
overdamped setup the solver reports zeta_s = None - there is no ratio, because the characteristic
equation has real roots - so the comparison raised TypeError, and analytics.py turned that into
HTTP 400 "Check the submitted parameters and try again": a refusal that blamed the caller for our
crash, on a body QuarterCarKPIs explicitly allows.

A second defect sat behind the first. The None fallback read result.metrics, a field
QuarterCarResult does not have - it lives on QuarterCarKPIs and _reconstruct_result deletes it from
the dump - so it always produced 0.0. Guarding the TypeError alone would have published a CONFLICT
verdict reading "ζ = 0.00": a damping ratio the solver never computed, which is worse than the 400
because a 400 at least refuses rather than answers.

These tests pin the answer, not the physics: the verdict names the overdamped condition, no
damping-ratio number appears in it, and the response marks the ratio rule as one that did not run.
"""
import re

VERDICT_PATH = "/api/v1/analyze/verdict"


def _overdamped_kpis() -> dict:
    """A real solver run on an overdamped damper, shaped as the route's QuarterCarKPIs."""
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

    result = run_quarter_car_analysis(
        QuarterCarParams(m_s=300.0, m_u=35.0, k_s=25000.0, c=20000.0, k_t=200000.0),
        RoadProfile(profile_type="bump", amplitude=0.05, duration=2.0),
    )
    assert result.zeta_s is None, "this fixture needs a setup the solver reports as overdamped"
    return {
        "f_n_s": result.f_n_s,
        "f_n_u": result.f_n_u,
        "zeta_s": result.zeta_s,
        "rms_body_accel": result.rms_body_accel,
        "peak_susp_travel": result.peak_susp_travel,
        "peak_transmissibility": result.peak_transmissibility,
        "freq_at_peak_tx": result.freq_at_peak_tx,
    }


def _body() -> dict:
    return {
        "kpis": _overdamped_kpis(),
        "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": 20000.0, "success": True},
    }


class TestTheVerdictAnswersAnOverdampedSetup:
    async def test_the_route_answers_instead_of_blaming_the_parameters(self, authenticated_client):
        response = await authenticated_client.post(VERDICT_PATH, json=_body())

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["status"] == "OVERDAMPED", payload
        assert "overdamped" in payload["headline"].lower(), payload

    async def test_the_message_says_no_ratio_is_defined(self, authenticated_client):
        response = await authenticated_client.post(VERDICT_PATH, json=_body())

        payload = response.json()
        message = payload["message"].lower()
        assert "overdamped" in message, payload
        assert "no damping ratio is defined" in message, payload

    async def test_no_damping_ratio_number_appears_anywhere_in_the_verdict(
        self, authenticated_client
    ):
        """The failure this guards: a CONFLICT verdict printing "ζ = 0.00" for a ratio never computed."""
        response = await authenticated_client.post(VERDICT_PATH, json=_body())

        payload = response.json()
        text = " ".join([payload["headline"], payload["message"], payload["action"]])
        assert not re.search(r"ζ\s*=\s*[-+]?\d", text), text
        assert not re.search(r"zeta\s*=\s*[-+]?\d", text, re.IGNORECASE), text
        assert "0.00" not in text, text

    async def test_the_ratio_rule_is_reported_as_one_that_did_not_run(self, authenticated_client):
        response = await authenticated_client.post(VERDICT_PATH, json=_body())

        payload = response.json()
        joined = " ".join(payload.get("not_evaluated", []))
        assert "damping-ratio" in joined, payload
        assert "none was computed" in joined, joined
        assert payload["complete"] is False, payload

    async def test_the_score_is_still_a_number_the_response_carries(self, authenticated_client):
        response = await authenticated_client.post(VERDICT_PATH, json=_body())

        payload = response.json()
        assert isinstance(payload["score"], int)
        assert payload["score_label"], payload
