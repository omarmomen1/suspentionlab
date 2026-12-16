"""An unexpected failure in a route must not come back as a 4xx that blames the caller.

Eleven routes wrapped a service call in a catch-all and answered HTTP 400 "The request could not be
processed. Check the submitted parameters and try again." for anything that came out of it. On
master 60c46fc4 every test in the first class below fails with that 400, so a caller whose legal
request hit a fault in this process was told to check their parameters.

The rule these tests pin, per site:
  * an unexpected exception leaves as a 5xx that says the failure was ours, names no cause, and
    carries no blame;
  * a refusal the service declares through its own exception family keeps a 4xx, and its own
    sentence replaces the generic one;
  * an HTTPException raised deliberately is re-raised untouched;
  * a bad body is still refused by the request models with a 422 naming the field.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.api.routes import (
    analytics,
    blind_session_routes,
    setup_engineering_routes,
    solver_interop_routes,
)
from suspensionlab.backend.api.routes.simulate import full_car, half_car
from suspensionlab.shared.models import (
    FullCarSimulateRequest,
    HalfCarSimulateRequest,
    OptimizationResponse,
)
from suspensionlab.physics.full_car import FullCarDivergedError
from suspensionlab.backend.services.blind_engineering_service import (
    BlindEngineeringService,
    InvalidStateTransitionError,
)
from suspensionlab.backend.services.phase3l_setup_engineering_service import (
    Phase3LSetupEngineeringService,
    ValidityDomainViolationError,
)

USER = SimpleNamespace(
    user_id="user-test",
    team_id=None,
    team_role=None,
    org_role=None,
    email="test@suspensionlab.pro",
    name="Test User",
)

# Phrasings that put our crash on the caller. None may survive in a 5xx detail.
BLAME_PHRASES = ("submitted parameters", "check the", "could not be processed")


def _assert_honest_failure(exc: HTTPException) -> None:
    assert exc.status_code >= 500, f"an unexpected failure left as {exc.status_code}: {exc.detail!r}"
    detail = str(exc.detail).lower()
    for phrase in BLAME_PHRASES:
        assert phrase not in detail, f"the failure still blames the caller with {phrase!r}: {detail!r}"
    assert "our service" in detail or "our side" in detail, (
        f"the failure does not say it was ours: {detail!r}"
    )


# (endpoint name, service method it awaits, request fields the endpoint reads)
SETUP_SITES = [
    (
        "define_engineering_problem_endpoint",
        "create_engineering_problem",
        dict(
            problem_id="PROB-1",
            telemetry_session_id="TS-1",
            investigation_id=None,
            engineering_question_id=None,
            observable="roll_angle",
            baseline_metric=1.0,
            target_metric=0.5,
            operating_condition="dry",
            track_context=None,
            session_context=None,
            model_version="v1",
        ),
    ),
    (
        "formulate_causal_hypothesis_endpoint",
        "formulate_causal_hypothesis",
        dict(
            problem_id="PROB-1",
            hypothesis_id="HYP-1",
            hypothesis="Softer front spring raises mid-corner grip.",
            mechanism="load transfer",
            supporting_evidence=[],
            contradicting_evidence=[],
            affected_observables=["roll_angle"],
            candidate_parameters=["spring_rate_front"],
            expected_direction_of_effect={"roll_angle": "decrease"},
            confidence_uncertainty={"level": 0.9},
            model_version="v1",
        ),
    ),
    (
        "design_controlled_experiment_endpoint",
        "design_controlled_experiment",
        dict(
            problem_id="PROB-1",
            hypothesis_id="HYP-1",
            experiment_id="EXP-1",
            treatment_variables=["spring_rate_front"],
            control_variables=["damper_bump_front"],
            held_constant_variables=["tire_pressure"],
            measured_outputs=["roll_angle"],
            expected_effect={"roll_angle": "decrease"},
            constraints={},
            validity_domain={},
        ),
    ),
    (
        "create_setup_candidate_endpoint",
        "create_setup_candidate",
        dict(
            setup_id="SET-1",
            parent_setup_id=None,
            changed_parameters={"spring_rate_front": 90000.0},
            unchanged_parameters={},
            parameter_provenance={"spring_rate_front": "measured"},
            creation_reason="hypothesis HYP-1",
            validity_domain={},
            model_version="v1",
        ),
    ),
    (
        "create_decision_endpoint",
        "create_engineering_decision",
        dict(
            decision_code="DEC-1",
            selected_setup={"setup_id": "SET-1"},
            alternatives=[],
            outcome="accept",
            author=None,
            evidence=[],
            simulation_results=[],
            blind_validation_results=[],
        ),
    ),
    (
        "approve_decision_endpoint",
        "request_human_approval",
        dict(
            decision_code="DEC-1",
            approver_name=None,
            approver_role=None,
            approval_code="APR-1",
            notes="",
        ),
    ),
    (
        "generate_prediction_endpoint",
        "generate_track_test_prediction",
        dict(
            decision_id="DEC-1",
            candidate_setup_id="SET-1",
            prediction_id="PRED-1",
            baseline_metric=1.0,
            expected_candidate_metric=0.8,
            expected_delta=-0.2,
            uncertainty_interval=[-0.3, -0.1],
            operating_conditions={},
            failure_conditions=[],
        ),
    ),
    (
        "reconcile_post_track_endpoint",
        "reconcile_post_track_session",
        dict(
            prediction_id="PRED-1",
            actual_session_id="TS-2",
            reconciliation_id="REC-1",
            actual_measured_metrics={"roll_angle": 0.85},
        ),
    ),
]

SETUP_IDS = [site[0] for site in SETUP_SITES]


class TestAnUnexpectedFailureIsNeverTheCallersFault:
    @pytest.mark.parametrize("endpoint_name,service_method,fields", SETUP_SITES, ids=SETUP_IDS)
    async def test_setup_engineering_routes(self, monkeypatch, endpoint_name, service_method, fields):
        async def boom(**kwargs):
            raise RuntimeError("synthetic service crash")

        monkeypatch.setattr(Phase3LSetupEngineeringService, service_method, boom)

        endpoint = getattr(setup_engineering_routes, endpoint_name)
        with pytest.raises(HTTPException) as raised:
            await endpoint(req=SimpleNamespace(**fields), user=USER, db=None)

        _assert_honest_failure(raised.value)

    async def test_the_report_route(self, monkeypatch):
        def boom(*args, **kwargs):
            raise RuntimeError("synthetic report crash")

        monkeypatch.setattr(analytics, "generate_race_engineer_report", boom)
        request = analytics.RaceEngineerRequest(
            kpis=analytics.QuarterCarKPIs(
                f_n_s=1.2001,
                f_n_u=12.38,
                zeta_s=0.2824,
                rms_body_accel=1.2727,
                peak_susp_travel=0.0774,
                peak_transmissibility=2.1431,
                freq_at_peak_tx=1.1333,
            )
        )

        with pytest.raises(HTTPException) as raised:
            await analytics.analyze_report(payload=request)

        _assert_honest_failure(raised.value)

    async def test_the_verdict_route(self, monkeypatch):
        """The sibling route in the same file carried the identical blame sentence.

        /analyze/report and /analyze/verdict wrapped their service calls the same way and
        answered the same 400 for anything that came out. Fixing one and leaving the other
        would read as though the class had been handled.
        """

        def boom(*args, **kwargs):
            raise RuntimeError("synthetic verdict crash")

        monkeypatch.setattr(analytics, "generate_setup_verdict", boom)
        request = analytics.VerdictRequest(
            kpis=analytics.QuarterCarKPIs(
                f_n_s=1.2001,
                f_n_u=12.38,
                zeta_s=0.2824,
                rms_body_accel=1.2727,
                peak_susp_travel=0.0774,
                peak_transmissibility=2.1431,
                freq_at_peak_tx=1.1333,
            ),
            optimizer_output=OptimizationResponse(
                optimal_ks=30000.0, optimal_c=2000.0, success=True
            ),
        )

        with pytest.raises(HTTPException) as raised:
            await analytics.analyze_verdict(payload=request)

        _assert_honest_failure(raised.value)

    async def test_blind_session_creation(self, monkeypatch):
        async def boom(**kwargs):
            raise RuntimeError("synthetic service crash")

        monkeypatch.setattr(BlindEngineeringService, "create_session", boom)
        request = SimpleNamespace(
            name="Blind run",
            root_entity_type="TELEMETRY_SESSION",
            root_entity_id="TS-1",
            hidden_outcome_type="MEASURED_METRIC",
            hidden_outcome_id="roll_angle",
            configuration={},
        )

        with pytest.raises(HTTPException) as raised:
            await blind_session_routes.create_session(payload=request, user_context=USER, db=None)

        _assert_honest_failure(raised.value)

    async def test_the_cosim_preflight(self, monkeypatch):
        async def boom(**kwargs):
            raise RuntimeError("synthetic preflight crash")

        monkeypatch.setattr(
            solver_interop_routes._cosim_service, "preflight_validate_contract", boom
        )

        with pytest.raises(HTTPException) as raised:
            await solver_interop_routes.preflight_cosim_contract(
                contract_id="CONTRACT-1", user=USER, db=None
            )

        _assert_honest_failure(raised.value)


class TestTheServicesOwnRefusalKeepsA4xx:
    @pytest.mark.parametrize("endpoint_name,service_method,fields", SETUP_SITES, ids=SETUP_IDS)
    async def test_setup_engineering_refusals_keep_their_sentence(
        self, monkeypatch, endpoint_name, service_method, fields
    ):
        sentence = "Operating conditions exceed the model's validity envelope."

        async def refuse(**kwargs):
            raise ValidityDomainViolationError(sentence)

        monkeypatch.setattr(Phase3LSetupEngineeringService, service_method, refuse)

        endpoint = getattr(setup_engineering_routes, endpoint_name)
        with pytest.raises(HTTPException) as raised:
            await endpoint(req=SimpleNamespace(**fields), user=USER, db=None)

        assert raised.value.status_code == 400, (
            f"a declared refusal became {raised.value.status_code}: {raised.value.detail!r}"
        )
        assert raised.value.detail == sentence

    async def test_a_blind_session_refusal_keeps_its_sentence(self, monkeypatch):
        sentence = "Blind session is not in a state that allows this transition."

        async def refuse(**kwargs):
            raise InvalidStateTransitionError(sentence)

        monkeypatch.setattr(BlindEngineeringService, "create_session", refuse)
        request = SimpleNamespace(
            name="Blind run",
            root_entity_type="TELEMETRY_SESSION",
            root_entity_id="TS-1",
            hidden_outcome_type="MEASURED_METRIC",
            hidden_outcome_id="roll_angle",
            configuration={},
        )

        with pytest.raises(HTTPException) as raised:
            await blind_session_routes.create_session(payload=request, user_context=USER, db=None)

        assert raised.value.status_code == 400
        assert raised.value.detail == sentence


class TestARealRefusalSurvivesThroughTheRealService:
    """No stubs: the service is asked and it refuses. This is the case a stubbed
    RuntimeError cannot reach, and it is the one that regressed while the stubbed
    test passed."""

    async def test_an_entity_type_the_graph_does_not_carry_keeps_its_own_sentence(
        self, authenticated_client
    ):
        body = {
            "name": "Sweep check",
            "root_entity_type": "TELEMETRY_SESSION",
            "root_entity_id": "TS-1",
            "hidden_outcome_type": "MEASURED_METRIC",
            "hidden_outcome_id": "roll_angle",
            "configuration": {},
        }

        response = await authenticated_client.post("/api/v1/blind-sessions", json=body)

        assert response.status_code == 400, (
            "a caller-caused refusal was not answered as a refusal: "
            f"HTTP {response.status_code} {response.text}"
        )
        detail = response.json()["detail"]
        assert "Unsupported entity type" in detail, detail
        assert "TELEMETRY_SESSION" in detail, detail
        assert "submitted parameters" not in detail.lower(), detail


class TestADeliberateRefusalIsNotSwallowed:
    async def test_the_report_route_re_raises_it(self, monkeypatch):
        def refuse(*args, **kwargs):
            raise HTTPException(status_code=409, detail="This run is already being reported.")

        monkeypatch.setattr(analytics, "generate_race_engineer_report", refuse)
        request = analytics.RaceEngineerRequest(
            kpis=analytics.QuarterCarKPIs(
                f_n_s=1.2001,
                f_n_u=12.38,
                zeta_s=0.2824,
                rms_body_accel=1.2727,
                peak_susp_travel=0.0774,
                peak_transmissibility=2.1431,
                freq_at_peak_tx=1.1333,
            )
        )

        with pytest.raises(HTTPException) as raised:
            await analytics.analyze_report(payload=request)

        assert raised.value.status_code == 409
        assert raised.value.detail == "This run is already being reported."

    async def test_the_preflight_re_raises_it(self, monkeypatch):
        async def refuse(**kwargs):
            raise HTTPException(status_code=409, detail="This contract is already being validated.")

        monkeypatch.setattr(
            solver_interop_routes._cosim_service, "preflight_validate_contract", refuse
        )

        with pytest.raises(HTTPException) as raised:
            await solver_interop_routes.preflight_cosim_contract(
                contract_id="CONTRACT-1", user=USER, db=None
            )

        assert raised.value.status_code == 409
        assert raised.value.detail == "This contract is already being validated."

    async def test_a_missing_contract_is_still_a_404(self, monkeypatch):
        async def missing(**kwargs):
            raise FileNotFoundError("No coupling contract with that identifier.")

        monkeypatch.setattr(
            solver_interop_routes._cosim_service, "preflight_validate_contract", missing
        )

        with pytest.raises(HTTPException) as raised:
            await solver_interop_routes.preflight_cosim_contract(
                contract_id="CONTRACT-1", user=USER, db=None
            )

        assert raised.value.status_code == 404
        assert raised.value.detail == "No coupling contract with that identifier."


class TestTheEnvelopeTheCallerActuallySees:
    async def test_the_report_route_answers_a_problem_json_500(self, authenticated_client, monkeypatch):
        def boom(*args, **kwargs):
            raise RuntimeError("synthetic report crash")

        monkeypatch.setattr(analytics, "generate_race_engineer_report", boom)
        body = {
            "kpis": {
                "f_n_s": 1.2001,
                "f_n_u": 12.38,
                "zeta_s": 0.2824,
                "rms_body_accel": 1.2727,
                "peak_susp_travel": 0.0774,
                "peak_transmissibility": 2.1431,
                "freq_at_peak_tx": 1.1333,
            }
        }

        response = await authenticated_client.post("/api/v1/analyze/report", json=body)

        assert response.status_code >= 500, response.text
        payload = response.json()
        detail = str(payload["detail"]).lower()
        for phrase in BLAME_PHRASES:
            assert phrase not in detail, f"the 5xx still blames the caller: {detail!r}"
        assert payload.get("request_id"), "the 5xx dropped the request id"


class TestTheSimulateRoutes:
    """The two /simulate routes carried the same sentence with a different wording,
    so the first sweep missed them: "Full-car simulation failed. Check the submitted
    parameters and try again." They already refused a divergence at 422 and a
    timeout at 504; only the catch-all behind those was wrong."""

    @staticmethod
    def _payload(cls):
        return cls(params={}, profile={"profile_type": "step", "amplitude": 0.02, "duration": 0.05})

    @staticmethod
    def _step_aside(monkeypatch, module):
        async def allow(*args, **kwargs):
            return None

        monkeypatch.setattr(module, "assert_user_concurrency", allow)
        # #572 moved metering on these two routes from "charge before the solve" to "check the
        # quota before any solver time, record the run only once the answer exists", so a solve
        # that times out, diverges or fails costs nothing. meter_simulation is no longer imported
        # by full_car or half_car; the two calls that replace it are stubbed here. quarter_car
        # still calls meter_simulation directly and is untouched by this.
        monkeypatch.setattr(module, "assert_simulation_quota", allow)
        monkeypatch.setattr(module, "record_simulation_usage", allow)

    async def test_full_car_unexpected_failure_is_a_5xx(self, monkeypatch):
        self._step_aside(monkeypatch, full_car)

        async def boom(*args, **kwargs):
            raise RuntimeError("synthetic full-car crash")

        monkeypatch.setattr(full_car, "bounded_run", boom)

        with pytest.raises(HTTPException) as raised:
            await full_car.simulate_full_car(payload=self._payload(FullCarSimulateRequest), user=USER, db=None)

        _assert_honest_failure(raised.value)

    async def test_half_car_unexpected_failure_is_a_5xx(self, monkeypatch):
        self._step_aside(monkeypatch, half_car)

        async def boom(*args, **kwargs):
            raise RuntimeError("synthetic half-car crash")

        monkeypatch.setattr(half_car, "bounded_run", boom)

        with pytest.raises(HTTPException) as raised:
            await half_car.simulate_half_car(payload=self._payload(HalfCarSimulateRequest), user=USER, db=None)

        _assert_honest_failure(raised.value)

    async def test_a_full_car_divergence_is_still_a_422(self, monkeypatch):
        self._step_aside(monkeypatch, full_car)

        async def diverge(*args, **kwargs):
            raise FullCarDivergedError("integration diverged at t = 1.2 s")

        monkeypatch.setattr(full_car, "bounded_run", diverge)

        with pytest.raises(HTTPException) as raised:
            await full_car.simulate_full_car(payload=self._payload(FullCarSimulateRequest), user=USER, db=None)

        assert raised.value.status_code == 422
        assert "diverged" in str(raised.value.detail)

    async def test_a_half_car_timeout_is_still_a_504(self, monkeypatch):
        self._step_aside(monkeypatch, half_car)

        async def slow(*args, **kwargs):
            raise TimeoutError()

        monkeypatch.setattr(half_car, "bounded_run", slow)

        with pytest.raises(HTTPException) as raised:
            await half_car.simulate_half_car(payload=self._payload(HalfCarSimulateRequest), user=USER, db=None)

        assert raised.value.status_code == 504
        # Assert the decision rather than the sentence. #572 stopped holding the response and made a
        # timeout cost nothing, so what this pins is: the run was stopped rather than left running
        # behind the proxy, and the attempt was not charged. It used to pin the phrase "timed out",
        # which teaches the next person that rewording is the thing to avoid instead of that
        # restoring the charge is.
        detail = str(raised.value.detail)
        assert "stopped rather than left to be cut by the proxy" in detail
        assert "Nothing was charged" in detail
