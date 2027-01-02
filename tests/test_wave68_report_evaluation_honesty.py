"""A report that could not check a rule has to say so.

Measured on master 60c46fc4: POST /api/v1/analyze/report rebuilds a QuarterCarResult from a
QuarterCarKPIs body, and the report's comfort rules read rms_body_accel_wk, which that body never
carried. The reconstructed object therefore scored the dataclass default 0.0 and both comfort rules
were skipped on every run. The output did not say "not checked": it came back with one fewer
recommendation, which reads as a clean bill of health.

The same shape sits one layer up in the verdict route: params is Optional, and with it absent the
hardware-architecture rule loses its mass-ratio half, so the same KPIs score 57 instead of 17 with
nothing in the response saying a rule was skipped.

These tests pin the disclosure, not the physics: decision_engine.py is untouched, params stays
optional, and no mass or acceleration is invented.
"""
from __future__ import annotations

REPORT_PATH = "/api/v1/analyze/report"
VERDICT_PATH = "/api/v1/analyze/verdict"


def _kpis_at(c: float, *, m_u: float = 35.0, with_weighted: bool = False) -> dict:
    """A real solver run at this damper, shaped as the route's QuarterCarKPIs."""
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis

    result = run_quarter_car_analysis(
        QuarterCarParams(m_s=300.0, m_u=m_u, k_s=25000.0, c=c, k_t=200000.0),
        RoadProfile(profile_type="bump", amplitude=0.05, duration=2.0),
    )
    kpis = {
        "f_n_s": result.f_n_s,
        "f_n_u": result.f_n_u,
        "zeta_s": result.zeta_s,
        "rms_body_accel": result.rms_body_accel,
        "peak_susp_travel": result.peak_susp_travel,
        "peak_transmissibility": result.peak_transmissibility,
        "freq_at_peak_tx": result.freq_at_peak_tx,
    }
    if with_weighted:
        kpis["rms_body_accel_wk"] = result.rms_body_accel_wk
    return kpis


def _diagnoses(payload: dict) -> list[str]:
    return [r["diagnosis"] for r in payload["recommendations"]]


class TestTheReportSaysWhatItCouldNotCheck:
    async def test_ride_comfort_is_disclosed_when_the_weighted_rms_is_missing(
        self, authenticated_client
    ):
        # c = 3,500 N s/m: the real weighted RMS is 0.8875 m/s2, over the 0.8
        # threshold, so a correct report carries "Elevated Ride Harshness".
        response = await authenticated_client.post(
            REPORT_PATH, json={"kpis": _kpis_at(3500.0)}
        )

        assert response.status_code == 200, response.text
        payload = response.json()
        not_evaluated = payload.get("not_evaluated", [])
        joined = " ".join(not_evaluated)
        assert "rms_body_accel_wk" in joined, (
            f"the report dropped the comfort findings without saying why: {payload}"
        )
        assert "Ride comfort was not evaluated" in joined, joined
        assert "bottoming-out" in joined, (
            f"the compound rule is unreachable for the same reason and is not disclosed: {joined}"
        )
        assert "RIDE COMFORT" not in _diagnoses(payload), (
            "the comfort rule ran on a value the body never supplied"
        )
        assert "Optimal Damping" in _diagnoses(payload), (
            "the recommendations that were computable must still be there"
        )

    async def test_nothing_is_disclosed_and_comfort_is_reported_when_it_is_supplied(
        self, authenticated_client
    ):
        response = await authenticated_client.post(
            REPORT_PATH, json={"kpis": _kpis_at(3500.0, with_weighted=True)}
        )

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload.get("not_evaluated", None) == [], (
            f"a caller who supplied everything was told something was skipped: {payload}"
        )
        assert "Elevated Ride Harshness" in _diagnoses(payload), _diagnoses(payload)
        assert "Optimal Damping" in _diagnoses(payload), _diagnoses(payload)


class TestTheVerdictSaysWhatItCouldNotApply:
    async def test_the_mass_ratio_half_is_disclosed_when_params_is_missing(
        self, authenticated_client
    ):
        body = {
            "kpis": _kpis_at(2050.0, m_u=135.0),
            "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": 2050.0, "success": True},
        }

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 200, response.text
        payload = response.json()
        not_evaluated = payload.get("not_evaluated", [])
        joined = " ".join(not_evaluated)
        assert "m_u/m_s" in joined, (
            f"the verdict scored a setup with a rule switched off and said nothing: {payload}"
        )
        assert "params was not supplied" in joined, joined
        assert "f_n_u/f_n_s" in joined, (
            f"the disclosure must say which half did run: {joined}"
        )
        # 55, not master's 57. The bump profile now spans 1/(2f) instead of a fixed 0.35 s, so this
        # body's peak travel moves 91.0221 -> 95.2685 mm (+4.7%): a 0.25 s half-sine at the same
        # amplitude has a peak input velocity of 0.628 m/s against 0.449 m/s. The travel penalty is
        # the only term that reads it - 0.5 points per mm above 50 mm, 20.511 -> 22.634, +2.12
        # points - and it is the only term that moved: transmissibility 2.2053, damping ratio
        # 0.2811 and both natural frequencies are unchanged, because they are frequency-domain and
        # modal quantities that do not read the bump. Two points, rounded.
        assert payload["score"] == 55, payload
        assert payload["status"] == "CONFLICT"

    async def test_the_verdict_is_unchanged_and_silent_when_params_are_supplied(
        self, authenticated_client
    ):
        body = {
            "kpis": _kpis_at(2050.0, m_u=135.0),
            "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": 2050.0, "success": True},
            "params": {"m_s": 300.0, "m_u": 135.0, "k_s": 25000.0, "c": 2050.0, "k_t": 200000.0},
        }

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload.get("not_evaluated", None) == [], (
            f"a caller who supplied the masses was told something was skipped: {payload}"
        )
        # Same body as the test above and the same KPIs; the only difference is that params is
        # supplied, which adds the 40-point hardware penalty. So the same +2.12 travel points land
        # on 17 -> 15. Transmissibility, damping ratio and both natural frequencies are unchanged.
        assert payload["status"] == "CONFLICT"
        assert payload["headline"] == "CONFLICT DETECTED: HARDWARE ARCHITECTURE FLAW"
        assert payload["score"] == 15
        assert payload["score_label"] == "Solver/Reality Disagreement"
        assert "m_u/m_s = 0.45" in payload["message"], payload["message"]


class TestTheOldShapeWouldHavePassedForTheWrongReason:
    async def test_the_disclosure_is_a_list_of_sentences_not_a_recommendation(
        self, authenticated_client
    ):
        response = await authenticated_client.post(
            REPORT_PATH, json={"kpis": _kpis_at(3500.0)}
        )

        payload = response.json()
        assert isinstance(payload.get("not_evaluated"), list)
        assert all(isinstance(item, str) for item in payload["not_evaluated"])
        for item in payload["not_evaluated"]:
            assert item.strip(), "an empty disclosure is not a disclosure"


class TestTheOneBooleanAClientCanRead:
    """#442 settled the shape for /telemetry/sessions: complete is false and a
    sentence says why (routes/telemetry_routes.py: `"complete": unavailable is
    None`). These tests read only that boolean and nothing else, because a client
    that wants to know whether the answer is whole should not have to parse
    English to find out."""

    async def test_the_report_is_not_complete_when_the_weighted_rms_is_missing(
        self, authenticated_client
    ):
        response = await authenticated_client.post(REPORT_PATH, json={"kpis": _kpis_at(3500.0)})

        assert response.status_code == 200, response.text
        assert response.json()["complete"] is False, response.json()

    async def test_the_report_is_complete_when_every_input_is_supplied(
        self, authenticated_client
    ):
        response = await authenticated_client.post(
            REPORT_PATH, json={"kpis": _kpis_at(3500.0, with_weighted=True)}
        )

        assert response.status_code == 200, response.text
        assert response.json()["complete"] is True, response.json()

    async def test_the_verdict_is_not_complete_when_params_is_missing(
        self, authenticated_client
    ):
        body = {
            "kpis": _kpis_at(2050.0, m_u=135.0),
            "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": 2050.0, "success": True},
        }

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 200, response.text
        assert response.json()["complete"] is False, response.json()

    async def test_the_verdict_is_complete_when_the_masses_are_supplied(
        self, authenticated_client
    ):
        body = {
            "kpis": _kpis_at(2050.0, m_u=135.0),
            "optimizer_output": {"optimal_ks": 25000.0, "optimal_c": 2050.0, "success": True},
            "params": {"m_s": 300.0, "m_u": 135.0, "k_s": 25000.0, "c": 2050.0, "k_t": 200000.0},
        }

        response = await authenticated_client.post(VERDICT_PATH, json=body)

        assert response.status_code == 200, response.text
        assert response.json()["complete"] is True, response.json()

    def test_the_boolean_cannot_be_built_to_contradict_the_list(self):
        # The guard sits on the model, so a future route that fills the list and
        # forgets the flag still cannot reassure a caller.
        from suspensionlab.shared.models import RaceEngineerResponse, VerdictResponse

        report = RaceEngineerResponse(
            critical_flags=False,
            recommendations=[],
            not_evaluated=["Ride comfort was not evaluated."],
            complete=True,
        )
        assert report.complete is False

        verdict = VerdictResponse(
            status="OK",
            headline="h",
            message="m",
            action="a",
            score=100,
            score_label="b",
            not_evaluated=["Hardware architecture was only partly evaluated."],
            complete=True,
        )
        assert verdict.complete is False

        # And the honest default for a whole answer is True, not False.
        assert RaceEngineerResponse(critical_flags=False, recommendations=[]).complete is True
        assert VerdictResponse(
            status="OK", headline="h", message="m", action="a", score=100, score_label="b"
        ).complete is True
