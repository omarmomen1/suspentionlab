"""An overdamped setup is refused, and the refusal names overdamping.

Measured on 58e7c116 with a real solver run at 1.9x critical damping (c = 8845.7 N s/m on
m_s = 300 kg, k_s = 25000 N/m):

* the solver returns zeta_s = None, and its modal routine calls that mode
  "OVERDAMPED_OR_UNIDENTIFIED", because past critical damping there is no decaying oscillation to
  measure a ratio from;
* the route answered HTTP 400 "The request could not be processed. Check the submitted parameters
  and try again." while the log showed our own TypeError comparing None with a float. The driver
  was told their parameters were at fault for our crash.
* with 0.0 substituted for the solver's null, the same setup came back 200 with "Optimizer
  minimized RMS acceleration by dropping damping dangerously low (z = 0.00)" and the action
  "Increase rebound damping", the opposite of the truth for a car already past critical.

These tests pin the refusal and its wording. decision_engine.py is untouched, no threshold is
invented, and no damping ratio is fabricated.
"""
from __future__ import annotations

import math

VERDICT_PATH = "/api/v1/analyze/verdict"


def _critical_damping() -> float:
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
    }


class TestAnOverdampedSetupIsRefused:
    async def test_the_refusal_names_overdamping_and_does_not_score_it(self, authenticated_client):
        c = 1.9 * _critical_damping()
        result = _solved(c)
        assert result.zeta_s is None  # the solver's own answer past critical damping

        response = await authenticated_client.post(VERDICT_PATH, json=_body(result, c))

        assert response.status_code == 422, response.text
        payload = response.json()
        detail = payload["detail"]
        assert "overdamped" in detail.lower()
        assert "no sprung modal damping ratio" in detail.lower()
        # no fabricated verdict, no score, and none of the old blame
        assert "score" not in payload
        assert "check the submitted parameters" not in detail.lower()
        assert "dangerously low" not in detail.lower()

    async def test_a_body_without_a_damping_ratio_is_refused_without_calling_it_overdamped(
        self, authenticated_client
    ):
        c = 1.9 * _critical_damping()
        result = _solved(c)

        response = await authenticated_client.post(
            VERDICT_PATH, json=_body(result, c, drop_zeta=True)
        )

        assert response.status_code == 422, response.text
        detail = response.json()["detail"]
        assert "carried no sprung modal damping ratio" in detail.lower()
        assert "check the submitted parameters" not in detail.lower()


class TestALegalSetupStillGetsItsVerdict:
    async def test_an_underdamped_setup_is_still_scored_on_its_real_ratio(self, authenticated_client):
        c = 0.3 * _critical_damping()
        result = _solved(c)
        assert result.zeta_s is not None

        response = await authenticated_client.post(VERDICT_PATH, json=_body(result, c))

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["score"] is not None
        assert f"ζ = {result.zeta_s:.2f}" in payload["message"]
