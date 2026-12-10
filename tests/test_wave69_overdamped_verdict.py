"""An overdamped run gets a verdict, and the verdict carries no confidence number.

Measured on master 7a99eb4c with a real solver run at 1.9x critical damping
(c = 8845.7 N s/m on m_s = 300 kg, k_s = 25000 N/m): the quarter-car solver returns
zeta_s = None, because past critical damping the sprung mode has real poles and there is no
ratio to read. POST /api/v1/analyze/verdict answered HTTP 400 "The request could not be
processed. Check the submitted parameters and try again." while the log showed a TypeError
comparing None to 0.25 inside decision_engine. Substituting 0.0 for the solver's null is
worse: the same setup comes back 200 with "dropping damping dangerously low (z = 0.00)" and
the action "Increase rebound damping", the opposite of the truth for a car already past
critical damping.

So the route answers before decision_engine is called. The verdict says overdamped in the
words the quarter-car report already uses ("real poles", "damping ratio not identifiable"),
reports no confidence score, and says why there is none. An absent number with a reason is
honest; a number invented for the case is the defect.

decision_engine.py is untouched and pre_phase4_3_hashes.json does not move.
"""
from __future__ import annotations

import json
import math

VERDICT_PATH = "/api/v1/analyze/verdict"


def _critical_damping() -> float:
    """Critical damping of the sprung mass for the parameters these tests use."""
    from suspensionlab.physics.quarter_car import QuarterCarParams

    p = QuarterCarParams(m_s=300.0, m_u=35.0, k_s=25000.0, c=1.0, k_t=200000.0)
    return 2.0 * math.sqrt(p.k_s * p.MR ** 2 * p.m_s)


def _solved(c: float):
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

    return run_quarter_car_analysis(
        QuarterCarParams(m_s=300.0, m_u=35.0, k_s=25000.0, c=c, k_t=200000.0),
        RoadProfile(profile_type="bump", amplitude=0.05, duration=2.0),
    )


def _body(result, c: float, *, drop_zeta: bool = False) -> dict:
    kpis = {
        "f_n_s": result.f_n_s,
        "f_n_u": result.f_n_u,
        "zeta_s": result.zeta_s,
        "rms_body_accel": result.rms_body_accel,
        "peak_susp_travel": result.peak_susp_travel,
        "peak_transmissibility": result.peak_transmissibility,
        "freq_at_peak_tx": result.freq_at_peak_tx,
    }
    if drop_zeta:
        del kpis["zeta_s"]
    return {
        "kpis": kpis,
        "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": c, "success": True},
        "params": {"m_s": 300.0, "m_u": 35.0, "k_s": 25000.0, "c": c, "k_t": 200000.0},
    }


def _wording(payload: dict) -> str:
    return " ".join(
        [payload.get("headline", ""), payload.get("message", ""), payload.get("action", "")]
    ).lower()


class TestAnOverdampedRunIsAnswered:
    async def test_the_answer_is_a_verdict_and_not_a_refusal(self, authenticated_client):
        c = 1.9 * _critical_damping()
        result = _solved(c)
        # The premise: the solver's own answer past critical damping is no ratio at all.
        assert result.zeta_s is None

        response = await authenticated_client.post(VERDICT_PATH, json=_body(result, c))

        assert response.status_code == 200, response.text
        assert response.json()["status"] == "OVERDAMPED", response.text

    async def test_the_verdict_says_overdamped_in_the_words_the_report_uses(
        self, authenticated_client
    ):
        c = 1.9 * _critical_damping()
        result = _solved(c)

        payload = (
            await authenticated_client.post(VERDICT_PATH, json=_body(result, c))
        ).json()

        wording = _wording(payload)
        assert "overdamped" in wording, payload
        assert "real poles" in wording or "not identifiable" in wording, payload

    async def test_the_verdict_reports_no_confidence_number(self, authenticated_client):
        c = 1.9 * _critical_damping()
        result = _solved(c)

        payload = (
            await authenticated_client.post(VERDICT_PATH, json=_body(result, c))
        ).json()

        assert payload["score"] is None, (
            f"a setup with no damping ratio was given a confidence score: {payload}"
        )
        assert "not computable" in payload["score_label"].lower(), payload["score_label"]
        joined = " ".join(payload["not_evaluated"]).lower()
        assert "overdamped" in joined, joined
        assert "damping ratio" in joined, joined
        assert payload["complete"] is False, (
            "a verdict that could not score the setup reports itself as complete"
        )

    async def test_it_does_not_report_the_damping_ratio_as_zero(self, authenticated_client):
        c = 1.9 * _critical_damping()
        result = _solved(c)

        response = await authenticated_client.post(VERDICT_PATH, json=_body(result, c))

        assert response.status_code == 200, response.text
        payload = response.json()
        wording = _wording(payload)
        assert wording.strip(), f"a refusal carries no verdict wording to judge: {payload}"
        assert "dangerously low" not in wording, (
            f"an overdamped run was reported as dangerously underdamped: {payload}"
        )
        assert "increase rebound damping" not in wording, (
            f"the action tells a car past critical damping to add damping: {payload}"
        )

    async def test_a_missing_damping_ratio_is_not_called_overdamped(self, authenticated_client):
        # zeta_s is Optional in the request model, so a caller can leave it out entirely.
        # That is not the solver's answer for an overdamped run, and the verdict must not
        # assert a physical state the request never reported.
        c = 1.9 * _critical_damping()
        result = _solved(c)

        response = await authenticated_client.post(
            VERDICT_PATH, json=_body(result, c, drop_zeta=True)
        )

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["score"] is None, payload
        assert payload["status"] != "OVERDAMPED", (
            f"a body that never reported a damping ratio was called overdamped: {payload}"
        )
        assert "zeta_s was absent" in " ".join(payload["not_evaluated"]), payload


class TestADampedRunIsUnchanged:
    async def test_it_still_gets_a_score_and_a_status(self, authenticated_client):
        c = 0.4 * _critical_damping()
        result = _solved(c)
        assert result.zeta_s is not None

        response = await authenticated_client.post(VERDICT_PATH, json=_body(result, c))

        assert response.status_code == 200, response.text
        payload = response.json()
        assert isinstance(payload["score"], int), payload["score"]
        assert payload["status"] in {"ALIGNED", "CONFLICT"}, payload["status"]
        assert "overdamped" not in _wording(payload), payload


class TestThePublishedSchema:
    def test_the_response_model_permits_an_absent_score(self, app_instance):
        schema = app_instance.openapi()["components"]["schemas"]["VerdictResponse"]
        score = schema["properties"]["score"]
        assert "null" in json.dumps(score), (
            "the published schema still says a verdict always carries an integer score, so a "
            f"generated client would coerce an absent one: {score}"
        )
